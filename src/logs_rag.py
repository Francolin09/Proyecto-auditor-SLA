import contextvars #Crea una variable de contexto, parecido a una variable global
#con la diferencia principal que aísla el valor de cada hilo o tarea asincrónica
import hashlib
import json
import logging
import os
from logging.handlers import RotatingFileHandler
import sys
import uuid

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.output_parsers import StrOutputParser #Extrae el texto, manipula para estandarizar
from langchain_core.prompts import ChatPromptTemplate #Plantilla que incluye el rol de sistema
from langchain_core.runnables import RunnableLambda,RunnablePassthrough #Pasa un argumento al siguiente paso
from langchain_google_genai import ChatGoogleGenerativeAI #La clase que llama al modelo llm

try:
    from src.rag_indexer import cargar_vector_store, formatear_contexto, CARPETA_DB
    from src.consumir_gemini import modelo as NOMBRE_MODELO
    from src.prevencion_prompt_inyection import detectar_inyeccion, IntentoDeInyeccionError
except ModuleNotFoundError:
    from rag_indexer import cargar_vector_store, formatear_contexto, CARPETA_DB
    from consumir_gemini import modelo as NOMBRE_MODELO
    from prevencion_prompt_inyection import detectar_inyeccion, IntentoDeInyeccionError

RUTA_LOGS = os.path.join(os.path.dirname(CARPETA_DB), "rag_logs.jsonl") #en la raíz del proyecto

trace_id_var = contextvars.ContextVar("trace_id", default=None)

class JsonFormatter(logging.Formatter):
    def format(self,record):
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "msg": record.getMessage(),
            "trace_id": trace_id_var.get(),
        }
        if hasattr(record, "extra_data"):
            payload.update(record.extra_data)
        return json.dumps(payload, ensure_ascii=False)

logger = logging.getLogger("rag_politicas")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler(sys.stdout) #Imprimirá los eventos que se estén registrando
handler.setFormatter(JsonFormatter()) #Se establece el formato
archivo_handler = RotatingFileHandler(
    RUTA_LOGS,
    encoding="utf-8"
)
archivo_handler.setFormatter(JsonFormatter())
logger.handlers = [handler, archivo_handler]
logger.propagate = False #Evita que los logs se dupliquen

#No queremos guardar la consulta ni los chunks en crudo (pueden traer datos de contratos),
#así que generamos una huella hash para poder detectar duplicados sin exponer el contenido
def generar_huella(texto:str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


#BaseCallbackHandler ya tiene definidos los métodos que detectan cada evento en LangChain y sobreescribimos los que nos interesan:
#cuando la cadena comienza, cuando el retriever comienza y termina, cuando el modelo comienza y termina
class HandlerTrazabilidad(BaseCallbackHandler):
    #1 comienza la cadena
    def on_chain_start(self, serialized,inputs,*,run_id,parent_run_id=None, **kwargs):
        if parent_run_id is None: #Significa que es la cadena principal
            logger.info(
                "inicio_cadena",
                extra = {"extra_data": {
                    "root_run_id":str(run_id)
                    }
                }
            )
    def on_retriever_start(self,serialized,query,*,run_id,parent_run_id=None,metadata=None, **kwargs):
        #query: el texto exacto con el que se hace la búsqueda semántica en el manual de políticas
        #metadata: el diccionario que le pasamos en config
        logger.info(
            "retriever_start",
            extra={
                "extra_data": {
                    "run_id":str(run_id),
                    "parent_run_id":str(parent_run_id),
                    "query_len":len(query),
                    "query_hash":generar_huella(query),
                    "meta_trace":(metadata or {}).get("trace_id")
                }
            }
        )

    def on_retriever_end(self,documents,*,run_id,parent_run_id=None,**kwargs):
        #documents: la lista de Document (políticas) que recuperamos de la base vectorial
        docs_huellas = [generar_huella(d.page_content) for d in documents] #Hashea todos los chunks que recibimos
        logger.info(
            "retriever_end",
            extra = {
                "extra_data": {
                    "n_documents":len(documents),
                    "huellas_docs":docs_huellas
                }
            }
        )

    #Ciclo de vida del modelo
    #on_chat_model_start: dispara antes de enviar los mensajes (system + human)
    def on_chat_model_start(self,serialized,messages,*,run_id,parent_run_id=None,**kwargs):
        logger.info(
            "llm_start",
            extra = {
                "extra_data": {
                    "run_id":str(run_id),
                    "parent_run_id": str(parent_run_id),
                    "n_prompts": len(messages)
                }
            }
        )

    def on_llm_end(self,response,*,run_id,parent_run_id=None,**kwargs):
        #response: respuesta generada por la API
        generacion = response.generations[0][0]
        texto_salida = generacion.text
        mensaje = getattr(generacion, "message", None)
        uso = getattr(mensaje, "usage_metadata", None)
        extra = {
            "chars_respuesta":len(texto_salida),
            "respuesta_hash": generar_huella(texto_salida),
        }
        if uso:
            extra["tokens"] = {
                "input_tokens": uso.get("input_tokens", 0),
                "output_tokens": uso.get("output_tokens", 0),
                "total_tokens": uso.get("total_tokens", 0),
            }
        logger.info("llm_end", extra={"extra_data": extra})

def ejecutar_consulta(vector_store, pregunta:str,k:int=3):
    token = trace_id_var.set(f"trace-{uuid.uuid4().hex[:8]}")
    try:
        patrones = detectar_inyeccion(pregunta)
        if patrones:
            logger.warning("prompt_injection_bloqueado", extra={"extra_data": {"n_patrones": len(patrones)}})
            raise IntentoDeInyeccionError(f"Consulta bloqueada por seguridad: {len(patrones)} patrones detectados")

        retriever = vector_store.as_retriever(search_kwargs={"k":k})
        prompt = ChatPromptTemplate.from_messages([
            ("system", "Eres un auditor de contratos que responde según el manual de políticas internas de compra. Cita la fuente de cada afirmación con su número entre corchetes, como [1]. Si el contexto no alcanza para responder, dilo explícitamente en vez de inventar respuestas"),
            ("human", "Contexto: \n<contexto>\n{contexto}\n</contexto>\n\n Pregunta:{pregunta}")
        ])
        modelo = ChatGoogleGenerativeAI(model = NOMBRE_MODELO)
        runnable_contexto = RunnableLambda(
            lambda chunks: formatear_contexto([c for c in chunks if not detectar_inyeccion(c.page_content)])[0]
        )
        cadena = (
            {
                "contexto": retriever | runnable_contexto,
                "pregunta": RunnablePassthrough()
            }
            |prompt
            |modelo
            |StrOutputParser()
        )
        #La cadena toma la pregunta, busca en el vector store y pasa el resultado por formatear_contexto (contexto con [n]).
        #La pregunta original pasa intacta, se arma el prompt, se envía al modelo y se parsea el texto.
        handler_trazas = HandlerTrazabilidad() #Invoco la cadena pasándole el handler para detectar los eventos
        return cadena.invoke(
            pregunta,
            config = {
                "callbacks":[handler_trazas],
                "metadata":{"trace_id": trace_id_var.get()}
            }
        )
    finally:
        trace_id_var.reset(token) #Borro el trace_id para futuras consultas

if __name__ =="__main__":
    k=3
    vs = cargar_vector_store(CARPETA_DB)
    respuesta = ejecutar_consulta(vs,"¿Qué tope mínimo de multas exige la política en un contrato con SLA?",k)
    print(respuesta)

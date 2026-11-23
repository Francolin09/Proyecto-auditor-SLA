import os
try:
    from src.rag_indexer import cargar_vector_store, CARPETA_DB, CHUNK_SIZE, CHUNK_OVERLAP
except ModuleNotFoundError:
    from rag_indexer import cargar_vector_store, CARPETA_DB, CHUNK_SIZE, CHUNK_OVERLAP
from datetime import date

RUTA_REPORTE = os.path.join(os.path.dirname(CARPETA_DB), "resultados_evaluacion_rag.txt")

#Esta funcion dirá de los k que me trajo el retriever, qué fraccion realmente sirve y que devuelva 0.0 si no se devolvió ninguno
def precision_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float:
    if not ids_recuperados:
        return 0.0

    #Ahora recorro uno por uno cada id que devolvió el retriever, si acaso existe en ids relevantes, lo agrego a los acertados.    
    acertados = [i for i in ids_recuperados if i in ids_relevantes]

    return len(acertados)/len(ids_recuperados)

#Esta funcion dirá de todos los chunks relevantes que existen en el corpus, qué fraccion logré rescatar
#Devuelve None si la pregunta no tiene respuesta en corpus(ids_relevantes vacios)
def recall_at_k(ids_recuperados: list[str],ids_relevantes:set[str])->float|None:
    if not ids_relevantes:
        return None
    acertados = [ i for i in ids_recuperados if i in ids_relevantes]
    return len(acertados)/len(ids_relevantes) #La diferencia con la anterior es que aca la division es en los ids relevantes.
    #Eso es exhaustividad.

#Esta funcion es la media armonica entre precision y exhaustividad, equilibrio entre ambos para comparar
def f1_score(precision:float, recall: float | None) -> float:
    if recall is None or (precision + recall) == 0:
        return 0.0

    return 2* precision * recall / (precision + recall)

#Esta funcion correrá cada caso del conjunto de evaluaciones contra el retriever real de Chroma 
# y calculará precision, recall y F1.
def evaluar_recuperacion(retriever, casos: list[dict], k:int = 3):
    resultados = []
    for caso in casos:
        #Consultamos al retriever cuales son los chunks que me regresa la invocacion. ACÁ SE GASTAN TOKENS
        chunks = retriever.invoke(caso["pregunta"])

        #Extraemos los ids
        ids_recuperados = [c.id for c in chunks]

        #Calcular métricas
        p = precision_at_k(ids_recuperados, caso["ids_relevantes"])
        r = recall_at_k(ids_recuperados,caso["ids_relevantes"])
        f1 = f1_score(p,r)

        #Agregar esas métricas a los resultados
        resultados.append({
            "pregunta":caso["pregunta"],
            "ids_recuperados":ids_recuperados,
            "precision":p,
            "recall":r,
            "f1":f1
        })
    return resultados

def guardar_reporte(ruta_archivo:str, resultados: list[dict], k :int, chunk_size:int=200, chunk_overlap:int = 30):
    with open(ruta_archivo, "w", encoding="utf-8") as archivo:
        archivo.write(f"Fecha: {date.today()}\n")
        archivo.write(f"Configuración: k = {k}, chunk_size = {chunk_size}, chunk_overlap= {chunk_overlap} \n\n")

        for r in resultados:
            recall_txt = "n/a" if r['recall'] is None else f"{r['recall']:.2f}"
            archivo.write(f"P = {r['precision']:.2f} | R={recall_txt} | F1 = {r['f1']:.2f} | {r['pregunta']}\n")
        print(f"\nReporte guardado en {ruta_archivo}")

#Casos de evaluación del RAG de políticas. Los ids son los estables que crea rag_indexer.indexar_manual
#(politica_0 = sección 1, politica_1 = sección 2, ...). test_chunking.py verifica que sigan apuntando a la sección correcta.
CASOS_EVALUACION = [
    {
        "pregunta": "¿Qué tope mínimo de multas exige la política en un contrato con SLA?",
        "ids_relevantes": {"politica_2"},
    },
    {
        "pregunta": "¿Quién debe aprobar un contrato de 1.500 UF?",
        "ids_relevantes": {"politica_0"},
    },
    {
        "pregunta": "¿Cuántas cotizaciones necesito para una compra de 800 UF?",
        "ids_relevantes": {"politica_1"},
    },
    {
        "pregunta": "¿Cuándo se descuentan las multas de la factura del proveedor?",
        "ids_relevantes": {"politica_5"},
    },
    {
        "pregunta": "¿Qué multa mínima corresponde por atraso en la entrega de un suministro?",
        "ids_relevantes": {"politica_3"},
    },
    {
        "pregunta": "¿Qué obligaciones tiene un proveedor que trata datos personales?",
        "ids_relevantes": {"politica_6"},
    },
    {
        #Pregunta sin respuesta en el manual: recall = None (n/a)
        "pregunta": "¿Cuál es el horario de atención del casino de la empresa?",
        "ids_relevantes": set(),
    },
]


if __name__ == "__main__":
    k = 3
    vs = cargar_vector_store(CARPETA_DB)
    retriever = vs.as_retriever(search_kwargs={"k":k})

    resultados = evaluar_recuperacion(retriever,CASOS_EVALUACION,k)
    for r in resultados:
        print(r)

    guardar_reporte(RUTA_REPORTE, resultados, k, CHUNK_SIZE, CHUNK_OVERLAP)

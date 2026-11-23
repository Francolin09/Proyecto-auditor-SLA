#Herramientas personalizadas, memoria por contrato, aprobación humana (HITL) y trazabilidad
import os
import json
import queue
import threading
from datetime import datetime, timezone
from dotenv import load_dotenv
from langchain_core.tools import tool
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_classic.agents import (AgentExecutor, create_tool_calling_agent)
from pydantic import BaseModel, Field
from langchain_core.chat_history import InMemoryChatMessageHistory
from langchain_core.runnables.history import RunnableWithMessageHistory

try:
    from src.consumir_gemini import modelo as NOMBRE_MODELO
    from src.agente_con_herramientas import (
        buscar_politica_compra,
        calcular_multa_sla,
        convertir_uf_a_clp,
        auditar_clausula,
    )
except ModuleNotFoundError:
    from consumir_gemini import modelo as NOMBRE_MODELO
    from agente_con_herramientas import (
        buscar_politica_compra,
        calcular_multa_sla,
        convertir_uf_a_clp,
        auditar_clausula,
    )

#Configuraciones e inicializaciones
load_dotenv()
modelo = ChatGoogleGenerativeAI(model=NOMBRE_MODELO)

DIRECTORIO_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_TRAZAS = os.path.join(DIRECTORIO_RAIZ, "trazas_agente.jsonl")


#Persistencia y análisis de trazabilidad
def registrar_traza(session_id: str, entrada: str, resultado: dict, ruta_archivo: str = RUTA_TRAZAS) -> dict:
    """
    Registra en JSONL cada turno del agente con sus herramientas invocadas y la respuesta final.
    """
    registro = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "entrada": entrada,
        "acciones": [
            {
                "herramienta": accion.tool,
                "argumentos": accion.tool_input,
                "observacion": observacion,
            }
            for accion, observacion in resultado.get("intermediate_steps", [])
        ],
        "respuesta_final": resultado.get("output", ""),
    }

    with open(ruta_archivo, "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
    return registro


#Auditoría / Human in the loop
registro_aprobaciones = []


def esperar_aprobacion(mensaje: str, tiempo_limite_segundos: int = 300) -> bool:
    cola_respuesta = queue.Queue()

    def pedir_entrada():
        try:
            texto = input(mensaje)
            cola_respuesta.put(texto.strip().lower())
        except (EOFError, KeyboardInterrupt):
            cola_respuesta.put("")

    hilo = threading.Thread(target=pedir_entrada, daemon=True)
    hilo.start()

    try:
        respuesta = cola_respuesta.get(timeout=tiempo_limite_segundos)
        return respuesta == "s"
    except queue.Empty:
        print("Tiempo de espera agotado, solicitud denegada por timeout")
        return False


def registrar_aprobaciones(herramienta: str, argumentos: dict, aprobado: bool) -> None:
    registro_aprobaciones.append({
        "herramienta": herramienta,
        "argumentos": argumentos,
        "aprobado": aprobado,
        "fecha_hora": datetime.now().isoformat(),
    })


class ArgumentosConsultaContrato(BaseModel):
    """
    Esquema para documentar y validar argumentos de consulta de contrato campo por campo ante el LLM.
    """
    codigo_contrato: str = Field(
        description="Código identificador del contrato, por ejemplo CTR-2026-014"
    )
    incluir_historial: bool = Field(
        default=False,
        description="Si es True, incluye el historial completo de auditorías y eventos del contrato, no solo el estado actual"
    )


#Base de datos local de contratos auditados
CONTRATOS = {
    "CTR-2026-014": {
        "proveedor": "Servicios TI Andes SpA",
        "valor_mensual_uf": 100.0,
        "actual": "Vigente con observación: tope de multa SLA de 10% (inferior al 15% exigido por política)",
        "historial": [
            "2026-10-01: Orden de compra emitida (100 UF/mes)",
            "2026-10-15: Cláusula SLA observada por tope de 10%",
            "2026-11-02: Incidente de 8 horas de indisponibilidad reportado",
        ],
    },
    "CTR-2026-021": {
        "proveedor": "Logística Austral Ltda.",
        "valor_mensual_uf": 250.0,
        "actual": "Conforme a política de compras (SLA 99,5%, tope 15%, arbitraje CAM Santiago)",
        "historial": [
            "2026-09-10: Revisión legal aprobada por Fiscalía",
            "2026-09-20: Boleta de garantía del 5% recepcionada",
        ],
    },
}


#Herramientas
@tool(args_schema=ArgumentosConsultaContrato)
def consultar_estado_contrato_detallado(codigo_contrato: str, incluir_historial: bool = False) -> str:
    """
    Consulta el estado de auditoría de un contrato con proveedor, con opción de incluir su historial completo.
    """
    contrato = CONTRATOS.get(codigo_contrato)
    if contrato is None:
        return f"No se encontró un contrato con el código {codigo_contrato}"
    if not incluir_historial:
        return f"{contrato['proveedor']} ({contrato['valor_mensual_uf']} UF/mes): {contrato['actual']}"
    historial = "; ".join(contrato["historial"])
    return f"{contrato['proveedor']} ({contrato['valor_mensual_uf']} UF/mes): {contrato['actual']} (historial: {historial})"


@tool
def aplicar_descuento_factura(codigo_contrato: str, monto_uf: float) -> str:
    """
    Aplica un descuento por multa de SLA en la factura del mes siguiente del proveedor.
    Acción financiera irreversible: requiere aprobación humana del administrador del contrato antes de ejecutarse.
    """
    mensaje = (
        f"[SUPERVISION HUMANA REQUERIDA] Se solicita descontar {monto_uf} UF en la factura "
        f"del contrato {codigo_contrato}. ¿Desea aprobar? (s/n): "
    )

    aprobado = esperar_aprobacion(mensaje, tiempo_limite_segundos=15)

    registrar_aprobaciones(
        herramienta="aplicar_descuento_factura",
        argumentos={"codigo_contrato": codigo_contrato, "monto_uf": monto_uf},
        aprobado=aprobado,
    )
    if not aprobado:
        return "Descuento en factura no aprobado por el supervisor o cancelado por timeout"
    return f"Descuento de {monto_uf} UF aprobado y aplicado en la factura del contrato {codigo_contrato}"


#Listado de herramientas del agente con memoria
herramientas = [
    consultar_estado_contrato_detallado,
    buscar_politica_compra,
    calcular_multa_sla,
    convertir_uf_a_clp,
    auditar_clausula,
    aplicar_descuento_factura,
]

#Gestión de historial en memoria (una sesión por contrato o analista)
historiales = {}


def obtener_historial(session_id: str) -> InMemoryChatMessageHistory:
    if session_id not in historiales:
        historiales[session_id] = InMemoryChatMessageHistory()
    return historiales[session_id]


#Construcción del agente
prompt_agente = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un auditor inteligente de contratos, SLAs y políticas de compra. "
        "Responde usando las herramientas disponibles para consultar contratos, políticas, "
        "calcular multas, convertir UF a CLP o solicitar descuentos en factura."
    ),
    MessagesPlaceholder("chat_history"),
    (
        "human", "{entrada}"
    ),
    MessagesPlaceholder("agent_scratchpad"),
])

agente = create_tool_calling_agent(modelo, herramientas, prompt_agente)

ejecutor_agente = AgentExecutor(
    agent=agente,
    tools=herramientas,
    verbose=True,
    return_intermediate_steps=True,
)

# **d conserva todas las claves del resultado (incluyendo intermediate_steps) y normaliza output a str
limpiar_salida = RunnableLambda(
    lambda d: {**d, "output": d["output"][0]["text"] if isinstance(d.get("output"), list) else d.get("output")}
)

cadena_agente = ejecutor_agente | limpiar_salida

#Agente con memoria por sesión
agente_con_memoria = RunnableWithMessageHistory(
    cadena_agente,
    obtener_historial,
    input_messages_key="entrada",
    history_messages_key="chat_history",
    output_messages_key="output",
)


if __name__ == "__main__":
    config_contrato = {"configurable": {"session_id": "CTR-2026-014"}}
    entrada = "¿Cuál es el estado del contrato CTR-2026-014 con su historial y cuánto sería la multa por 8 horas de caída con multa de 2 UF/hora y tope de 10%?"
    resultado = agente_con_memoria.invoke(
        {"entrada": entrada},
        config_contrato,
    )

    print(resultado["output"])
    registrar_traza(
        session_id=config_contrato["configurable"]["session_id"],
        entrada=entrada,
        resultado=resultado,
    )

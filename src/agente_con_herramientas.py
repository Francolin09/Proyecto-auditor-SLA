from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.tools import tool
from langchain_classic.agents import (AgentExecutor, create_tool_calling_agent)
from langchain_core.prompts import (ChatPromptTemplate, MessagesPlaceholder)
from pydantic import BaseModel, Field

try:
    from src.consumir_gemini import obtener_indicador_economico, modelo as NOMBRE_MODELO
    from src.enrutamiento import cadena_robusta, procesar_mensaje_seguro
    from src.rag_indexer import cargar_vector_store, formatear_contexto, CARPETA_DB
except ModuleNotFoundError:
    from consumir_gemini import obtener_indicador_economico, modelo as NOMBRE_MODELO
    from enrutamiento import cadena_robusta, procesar_mensaje_seguro
    from rag_indexer import cargar_vector_store, formatear_contexto, CARPETA_DB

load_dotenv()

modelo = ChatGoogleGenerativeAI(model=NOMBRE_MODELO)


class ArgumentosCalculoMultaSLA(BaseModel):
    """
    Esquema para documentar y validar argumentos del cálculo de penalidad SLA ante el LLM.
    """
    horas_indisponibilidad: float = Field(
        description="Horas de indisponibilidad adicionales bajo el SLA comprometido (ej. 6.0)"
    )
    multa_uf_por_hora: float = Field(
        description="Multa en UF por cada hora de indisponibilidad (ej. 2.0)"
    )
    valor_mensual_contrato_uf: float = Field(
        description="Valor mensual total del contrato en UF para calcular el tope (ej. 100.0)"
    )
    tope_porcentaje: float = Field(
        default=10.0,
        description="Porcentaje máximo de multa sobre el valor mensual del contrato (ej. 10.0 para 10%)"
    )


@tool(args_schema=ArgumentosCalculoMultaSLA)
def calcular_multa_sla(
    horas_indisponibilidad: float,
    multa_uf_por_hora: float,
    valor_mensual_contrato_uf: float,
    tope_porcentaje: float = 10.0,
) -> str:
    """
    Calcula la penalidad en UF por incumplimiento de SLA aplicando el tope porcentual del contrato.
    Usar cuando la pregunta requiera calcular una multa o penalidad de disponibilidad.
    """
    if horas_indisponibilidad < 0 or multa_uf_por_hora < 0 or valor_mensual_contrato_uf <= 0 or tope_porcentaje <= 0:
        return "Argumentos inválidos: los montos y porcentajes deben ser positivos."

    multa_bruta_uf = round(horas_indisponibilidad * multa_uf_por_hora, 2)
    tope_uf = round(valor_mensual_contrato_uf * (tope_porcentaje / 100.0), 2)
    multa_aplicable_uf = min(multa_bruta_uf, tope_uf)
    tope_aplicado = multa_bruta_uf > tope_uf

    estado_tope = "sí (limitada por tope)" if tope_aplicado else "no"
    return (
        f"Multa bruta: {multa_bruta_uf:.2f} UF | "
        f"Tope ({tope_porcentaje:.1f}%): {tope_uf:.2f} UF | "
        f"Multa aplicable: {multa_aplicable_uf:.2f} UF | "
        f"Tope activado: {estado_tope}"
    )


@tool
def convertir_uf_a_clp(monto_uf: float) -> str:
    """
    Convierte un monto en UF a pesos chilenos (CLP) consultando el valor actual de la UF en mindicador.cl.
    Usar cuando el analista pida valorizar una multa o contrato en pesos.
    """
    try:
        indicador = obtener_indicador_economico("uf")
        valor_uf = float(indicador["valor"])
        monto_clp = round(monto_uf * valor_uf)
        return f"{monto_uf:.2f} UF equivalen a ${monto_clp:,} CLP (UF = ${valor_uf:,.2f} al {indicador['fecha'][:10]})"
    except Exception as error:
        return f"No se pudo convertir UF a CLP: {error}"


@tool
def buscar_politica_compra(consulta: str) -> str:
    """
    Busca información en el Manual de Políticas Internas de Compra y Contratación de Proveedores.
    Devuelve los fragmentos relevantes numerados con su fuente para citar como [1], [2], etc.
    """
    try:
        vs = cargar_vector_store(CARPETA_DB)
        retriever = vs.as_retriever(search_kwargs={"k": 2})
        chunks = retriever.invoke(consulta)
        if not chunks:
            return "No se encontró información sobre esa consulta en el manual de políticas."
        contexto, citas = formatear_contexto(chunks)
        resumen_citas = ", ".join(f"[{k}] {v}" for k, v in citas.items())
        return f"{contexto}\n\nFuentes: {resumen_citas}"
    except Exception as error:
        return f"No se pudo consultar el manual de políticas: {error}"


@tool
def auditar_clausula(texto_clausula: str) -> str:
    """
    Audita una cláusula contractual usando la cadena con enrutamiento Financiero/SLA vs. Legal/Normativo.
    Devuelve el diagnóstico estructurado (tipo_clausula, categoria_riesgo, nivel_riesgo, observaciones).
    """
    reporte = procesar_mensaje_seguro(cadena_robusta, texto_clausula)
    return (
        f"Tipo: {reporte.get('tipo_clausula')} | "
        f"Categoría: {reporte.get('categoria_riesgo')} | "
        f"Riesgo: {reporte.get('nivel_riesgo')} | "
        f"Revisión legal: {reporte.get('requiere_revision_legal')} | "
        f"Observaciones: {reporte.get('observaciones')}"
    )


herramientas = [buscar_politica_compra, calcular_multa_sla, convertir_uf_a_clp, auditar_clausula]

#plantilla con system instruction
prompt_agente = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres un auditor inteligente de contratos, SLAs y políticas de compra. "
        "Responde usando las herramientas disponibles cuando necesites consultar políticas internas, "
        "calcular multas de SLA, convertir UF a CLP o auditar una cláusula."
    ),
    (
        "human", "{entrada}"
    ),
    MessagesPlaceholder("agent_scratchpad") #Espacio donde LangChain anota pasos razonar-actuar-observar
])


agente = create_tool_calling_agent(modelo, herramientas, prompt_agente)

ejecutor_agente = AgentExecutor(
    agent=agente,
    tools=herramientas,
    verbose=True,
)


if __name__ == "__main__":
    resultado = ejecutor_agente.invoke(
        {
            "entrada": (
                "En un contrato de 100 UF mensuales con multa de 2 UF por hora y tope de 10%, "
                "el proveedor tuvo 8 horas de indisponibilidad. ¿Cuántas UF se cobran y cuánto es en CLP?"
            )
        }
    )
    salida = resultado["output"]
    texto_final = salida[0]["text"] if isinstance(salida, list) else salida
    print("Respuesta Final: ", texto_final)

from typing import Annotated
from fastapi import FastAPI, HTTPException, Path

from servicio.errores import (
    RESPUESTAS_CON_SEGURIDAD,
    RESPUESTAS_ERROR_COMUNES,
    RESPUESTAS_RECURSO,
    registrar,
)
from servicio.esquemas import (
    CalculoMultaSLA,
    ConsultaPolitica,
    EstadoContrato,
    ReporteAuditoria,
    RespuestaPolitica,
    ResultadoMultaSLA,
    SolicitudAuditoria,
)
from src.agente_con_memoria import CONTRATOS
from src.consumir_gemini import obtener_indicador_economico
from src.enrutamiento import cadena_robusta, procesar_mensaje_seguro
from src.prevencion_prompt_inyection import IntentoDeInyeccionError, detectar_inyeccion
from src.rag_indexer import CARPETA_DB, cargar_vector_store
from src.registro_rag import guardar_registro_json, registrar_consulta

app = FastAPI(
    title="Auditor Inteligente de Contratos, SLAs y Políticas de Compra",
    version="1.0.0",
    description="API para consultar políticas internas de compra (RAG con citas), auditar cláusulas contractuales, revisar contratos y calcular penalidades SLA.",
)

registrar(app) # Activa manejadores uniformes para 400, 404, 405, 422 y 500


@app.get("/health", tags=["sistema"], summary="Estado del servicio")
def health():
    return {
        "estado": "ok",
        "servicio": "Auditor Inteligente de Contratos, SLAs y Políticas de Compra",
        "version": app.version,
    }


@app.post(
    "/politicas/consultar",
    tags=["politicas"],
    summary="Consulta el manual de políticas de compra mediante RAG con citas",
    response_model=RespuestaPolitica,
    responses=RESPUESTAS_CON_SEGURIDAD,
)
def consultar_politicas(datos: ConsultaPolitica):
    vs = cargar_vector_store(CARPETA_DB)
    registro = registrar_consulta(vs, datos.pregunta, k=datos.k)
    guardar_registro_json(registro)
    return RespuestaPolitica(
        trace_id=registro["trace_id"],
        respuesta=registro["respuesta_generada"],
        fuentes=list(registro["citas_disponibles"].values()),
        tiempo_total_ms=registro["tiempo_total_ms"],
        costo_estimado=registro["costo_estimado"],
    )


@app.post(
    "/clausulas/auditar",
    tags=["auditoria"],
    summary="Audita una cláusula contractual con enrutamiento Financiero/SLA vs. Legal/Normativo",
    response_model=ReporteAuditoria,
    responses=RESPUESTAS_CON_SEGURIDAD,
)
def auditar_clausula(datos: SolicitudAuditoria):
    patrones = detectar_inyeccion(datos.texto)
    if patrones:
        raise IntentoDeInyeccionError(
            f"Cláusula bloqueada por seguridad: se detectaron {len(patrones)} patrones sospechosos"
        )
    reporte = procesar_mensaje_seguro(cadena_robusta, datos.texto)
    return ReporteAuditoria(**reporte)


@app.get(
    "/contratos/{codigo_contrato}",
    tags=["contratos"],
    summary="Consulta el estado de auditoría de un contrato",
    response_model=EstadoContrato,
    responses=RESPUESTAS_RECURSO,
)
def consultar_contrato(
    codigo_contrato: Annotated[
        str,
        Path(pattern=r"^CTR-\d{4}-\d{3}$", description="Identificador con formato CTR-0000-000"),
    ],
    incluir_historial: bool = False,
):
    contrato = CONTRATOS.get(codigo_contrato)
    if contrato is None:
        raise HTTPException(status_code=404, detail=f"No se encontró el contrato {codigo_contrato}")

    return EstadoContrato(
        codigo_contrato=codigo_contrato,
        proveedor=contrato["proveedor"],
        valor_mensual_uf=contrato["valor_mensual_uf"],
        estado=contrato["actual"],
        historial=contrato["historial"] if incluir_historial else None,
    )


@app.post(
    "/multas/calcular",
    tags=["auditoria"],
    summary="Calcula penalidad SLA en UF con tope porcentual y conversión opcional a CLP",
    response_model=ResultadoMultaSLA,
    responses=RESPUESTAS_ERROR_COMUNES,
)
def calcular_multa(datos: CalculoMultaSLA):
    multa_bruta_uf = round(datos.horas_indisponibilidad * datos.multa_uf_por_hora, 2)
    tope_uf = round(datos.valor_mensual_contrato_uf * (datos.tope_porcentaje / 100.0), 2)
    multa_aplicable_uf = min(multa_bruta_uf, tope_uf)

    valor_uf_clp = None
    multa_aplicable_clp = None
    if datos.convertir_clp:
        indicador = obtener_indicador_economico("uf")
        valor_uf_clp = float(indicador["valor"])
        multa_aplicable_clp = round(multa_aplicable_uf * valor_uf_clp)

    return ResultadoMultaSLA(
        multa_bruta_uf=multa_bruta_uf,
        tope_uf=tope_uf,
        multa_aplicable_uf=multa_aplicable_uf,
        tope_activado=multa_bruta_uf > tope_uf,
        cumple_politica_tope=datos.tope_porcentaje >= 15.0, # Sección 3 del manual de políticas
        valor_uf_clp=valor_uf_clp,
        multa_aplicable_clp=multa_aplicable_clp,
    )

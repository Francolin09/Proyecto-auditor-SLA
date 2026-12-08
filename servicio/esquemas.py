from pydantic import BaseModel, Field, ConfigDict


class DetalleCampoError(BaseModel):
    campo: str
    problema: str


class RespuestaError(BaseModel):
    codigo: str = Field(examples=["no_encontrado"])
    mensaje: str = Field(examples=["No se encontró el recurso solicitado"])
    campos: list[DetalleCampoError] | None = None


class ConsultaPolitica(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    pregunta: str = Field(
        description="Pregunta sobre el Manual de Políticas Internas de Compra",
        examples=["¿Qué tope mínimo de multas exige la política en un contrato con SLA?"],
        min_length=5,
        max_length=500,
    )
    k: int = Field(
        default=3,
        ge=1,
        le=5,
        description="Cantidad de fragmentos del manual a recuperar",
    )


class RespuestaPolitica(BaseModel):
    trace_id: str
    respuesta: str
    fuentes: list[str]
    tiempo_total_ms: float
    costo_estimado: str | None = None


class SolicitudAuditoria(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    texto: str = Field(
        description="Texto de la cláusula contractual o SLA a auditar",
        examples=[
            "El Proveedor garantiza una disponibilidad mensual de 99,5%. "
            "Por cada hora adicional de indisponibilidad se aplicará una multa de 2 UF, "
            "con un tope del 10% del valor mensual del contrato."
        ],
        min_length=10,
        max_length=3000,
    )


class ReporteAuditoria(BaseModel):
    tipo_clausula: str
    categoria_riesgo: str
    nivel_riesgo: str
    requiere_revision_legal: bool
    montos: list[dict]
    plazos: list[dict]
    observaciones: str
    resumen_simple: str


class EstadoContrato(BaseModel):
    codigo_contrato: str
    proveedor: str
    valor_mensual_uf: float
    estado: str
    historial: list[str] | None = None


class CalculoMultaSLA(BaseModel):
    horas_indisponibilidad: float = Field(ge=0, description="Horas adicionales de indisponibilidad")
    multa_uf_por_hora: float = Field(ge=0, description="Multa pactada en UF por hora")
    valor_mensual_contrato_uf: float = Field(gt=0, description="Valor mensual total del contrato en UF")
    tope_porcentaje: float = Field(default=10.0, gt=0, le=100, description="Tope porcentual de multa mensual")
    convertir_clp: bool = Field(default=False, description="Si es True, valoriza la multa en CLP con mindicador.cl")


class ResultadoMultaSLA(BaseModel):
    multa_bruta_uf: float
    tope_uf: float
    multa_aplicable_uf: float
    tope_activado: bool
    cumple_politica_tope: bool
    valor_uf_clp: float | None = None
    multa_aplicable_clp: int | None = None

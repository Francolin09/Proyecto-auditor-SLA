from unittest.mock import Mock, patch
import pytest
from fastapi.testclient import TestClient

from casos import CASOS
from servicio.main import app

cliente = TestClient(app, raise_server_exceptions=False)


# ---------- 1. Tabla compartida de casos (casos.py) ----------

@pytest.mark.parametrize("caso", CASOS, ids=[c["id"] for c in CASOS])
def test_tabla_de_casos(caso):
    respuesta = cliente.request(
        caso["metodo"],
        caso["ruta"],
        params=caso.get("params"),
        json=caso.get("json"),
    )
    assert respuesta.status_code == caso["esperado"]
    if "codigo_error" in caso:
        cuerpo = respuesta.json()
        assert cuerpo["codigo"] == caso["codigo_error"]
        assert "mensaje" in cuerpo


# ---------- 2. Privacidad en 422, endpoints con LLM/UF mockeados y error 500 ----------

def test_422_informa_campo_sin_filtrar_input():
    r = cliente.get("/contratos/INVALIDO")
    assert r.status_code == 422
    campo = r.json()["campos"][0]
    assert campo["campo"] == "codigo_contrato"
    assert "input" not in campo


def test_calcular_multa_con_conversion_clp():
    indicador_falso = {"codigo": "uf", "unidad_medida": "Pesos", "fecha": "2026-12-08T03:00:00.000Z", "valor": 39500.0}
    with patch("servicio.main.obtener_indicador_economico", return_value=indicador_falso):
        r = cliente.post(
            "/multas/calcular",
            json={
                "horas_indisponibilidad": 8,
                "multa_uf_por_hora": 2,
                "valor_mensual_contrato_uf": 100,
                "tope_porcentaje": 10,
                "convertir_clp": True,
            },
        )
    assert r.status_code == 200
    datos = r.json()
    assert datos["multa_aplicable_uf"] == 10.0
    assert datos["cumple_politica_tope"] is False
    assert datos["multa_aplicable_clp"] == 395000


def test_consultar_politicas_devuelve_citas_y_trace_id():
    registro_falso = {
        "trace_id": "trace-abc12345",
        "respuesta_generada": "El tope mínimo de multas en SLA es 15% [1].",
        "citas_disponibles": {1: "manual_politicas_compra.txt - 3. Multas exigibles en contratos con SLA"},
        "tiempo_total_ms": 1250.5,
        "costo_estimado": "0.000410",
    }
    with patch("servicio.main.cargar_vector_store", return_value=Mock()), \
         patch("servicio.main.registrar_consulta", return_value=registro_falso), \
         patch("servicio.main.guardar_registro_json"):
        r = cliente.post("/politicas/consultar", json={"pregunta": "¿Cuál es el tope mínimo en SLA?"})

    assert r.status_code == 200
    assert r.json()["trace_id"] == "trace-abc12345"
    assert r.json()["fuentes"] == ["manual_politicas_compra.txt - 3. Multas exigibles en contratos con SLA"]


def test_auditar_clausula_valida():
    reporte_falso = {
        "tipo_clausula": "SLA",
        "categoria_riesgo": "Financiero/SLA",
        "nivel_riesgo": "Alto",
        "requiere_revision_legal": True,
        "montos": [{"valor": 2, "moneda": "UF", "concepto": "multa por hora"}],
        "plazos": [],
        "observaciones": "Tope del 10% inferior al 15% de la política.",
        "resumen_simple": "Multa de 2 UF/hora con tope de 10%.",
    }
    with patch("servicio.main.procesar_mensaje_seguro", return_value=reporte_falso):
        r = cliente.post(
            "/clausulas/auditar",
            json={"texto": "Multa de 2 UF por hora de indisponibilidad, tope 10% mensual."},
        )
    assert r.status_code == 200
    assert r.json()["tipo_clausula"] == "SLA"


def test_error_interno_devuelve_500_generico():
    with patch("servicio.main.cargar_vector_store", side_effect=RuntimeError("fallo secreto de disco")):
        r = cliente.post("/politicas/consultar", json={"pregunta": "¿Cuál es el plazo de pago?"})
    assert r.status_code == 500
    assert r.json() == {"codigo": "error_interno", "mensaje": "Ocurrió un error inesperado"}


def test_openapi_documenta_respuestas_de_error():
    esquema = app.openapi()
    assert "404" in esquema["paths"]["/contratos/{codigo_contrato}"]["get"]["responses"]
    assert "400" in esquema["paths"]["/politicas/consultar"]["post"]["responses"]
    assert "422" in esquema["paths"]["/multas/calcular"]["post"]["responses"]
    assert "RespuestaError" in esquema["components"]["schemas"]

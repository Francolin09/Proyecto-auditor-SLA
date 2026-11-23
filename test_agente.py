import json
from unittest.mock import Mock, patch

import pytest
from langchain_core.documents import Document

from src import agente_con_herramientas
from src import agente_con_memoria
from src import prueba_embeddings
from src import tuning_opciones


# ---------- Herramientas del auditor (src/agente_con_herramientas.py) ----------

def test_calcular_multa_sla_aplica_tope_porcentual():
    # 8h * 2 UF = 16 UF bruta, pero el tope de 10% sobre 100 UF es 10 UF
    resultado = agente_con_herramientas.calcular_multa_sla.invoke({
        "horas_indisponibilidad": 8.0,
        "multa_uf_por_hora": 2.0,
        "valor_mensual_contrato_uf": 100.0,
        "tope_porcentaje": 10.0,
    })

    assert "Multa bruta: 16.00 UF" in resultado
    assert "Tope (10.0%): 10.00 UF" in resultado
    assert "Multa aplicable: 10.00 UF" in resultado
    assert "sí (limitada por tope)" in resultado


def test_calcular_multa_sla_sin_activar_tope():
    resultado = agente_con_herramientas.calcular_multa_sla.invoke({
        "horas_indisponibilidad": 2.0,
        "multa_uf_por_hora": 2.0,
        "valor_mensual_contrato_uf": 100.0,
    })

    assert "Multa aplicable: 4.00 UF" in resultado
    assert "Tope activado: no" in resultado


def test_convertir_uf_a_clp_usa_indicador_economico():
    indicador_falso = {
        "codigo": "uf",
        "unidad_medida": "Pesos",
        "fecha": "2026-11-23T03:00:00.000Z",
        "valor": 39500.0,
    }
    with patch("src.agente_con_herramientas.obtener_indicador_economico", return_value=indicador_falso):
        texto = agente_con_herramientas.convertir_uf_a_clp.invoke({"monto_uf": 10.0})

    assert "10.00 UF equivalen a $395,000 CLP" in texto
    assert "2026-11-23" in texto


def test_buscar_politica_compra_devuelve_contexto_con_citas():
    chunk = Document(
        page_content="## 3. Multas exigibles\nEl tope mínimo es 15%.",
        metadata={"fuente": "manual_politicas_compra.txt", "seccion": "3. Multas exigibles"},
    )
    retriever_falso = Mock()
    retriever_falso.invoke.return_value = [chunk]
    vs_falso = Mock()
    vs_falso.as_retriever.return_value = retriever_falso

    with patch("src.agente_con_herramientas.cargar_vector_store", return_value=vs_falso):
        respuesta = agente_con_herramientas.buscar_politica_compra.invoke(
            {"consulta": "tope de multas en SLA"}
        )

    assert "[1] ## 3. Multas exigibles" in respuesta
    assert "Fuentes: [1] manual_politicas_compra.txt - 3. Multas exigibles" in respuesta


def test_auditar_clausula_invoca_enrutamiento():
    reporte_falso = {
        "tipo_clausula": "SLA",
        "categoria_riesgo": "Financiero/SLA",
        "nivel_riesgo": "Alto",
        "requiere_revision_legal": True,
        "observaciones": "Tope de 10% menor al 15% exigido por política.",
    }
    with patch("src.agente_con_herramientas.procesar_mensaje_seguro", return_value=reporte_falso):
        salida = agente_con_herramientas.auditar_clausula.invoke(
            {"texto_clausula": "Multa de 2 UF por hora con tope de 10%."}
        )

    assert "Tipo: SLA" in salida
    assert "Riesgo: Alto" in salida
    assert "Tope de 10%" in salida


# ---------- Memoria, HITL y trazas (src/agente_con_memoria.py) ----------

def test_consultar_estado_contrato_con_y_sin_historial():
    sin_hist = agente_con_memoria.consultar_estado_contrato_detallado.invoke(
        {"codigo_contrato": "CTR-2026-014", "incluir_historial": False}
    )
    con_hist = agente_con_memoria.consultar_estado_contrato_detallado.invoke(
        {"codigo_contrato": "CTR-2026-014", "incluir_historial": True}
    )
    inexistente = agente_con_memoria.consultar_estado_contrato_detallado.invoke(
        {"codigo_contrato": "CTR-9999", "incluir_historial": False}
    )

    assert "Servicios TI Andes SpA" in sin_hist
    assert "historial:" not in sin_hist
    assert "historial:" in con_hist
    assert "No se encontró un contrato" in inexistente


def test_aplicar_descuento_factura_aprobado_y_rechazado():
    agente_con_memoria.registro_aprobaciones.clear()

    with patch("src.agente_con_memoria.esperar_aprobacion", return_value=True):
        ok = agente_con_memoria.aplicar_descuento_factura.invoke(
            {"codigo_contrato": "CTR-2026-014", "monto_uf": 10.0}
        )
    with patch("src.agente_con_memoria.esperar_aprobacion", return_value=False):
        rechazo = agente_con_memoria.aplicar_descuento_factura.invoke(
            {"codigo_contrato": "CTR-2026-014", "monto_uf": 10.0}
        )

    assert "aprobado y aplicado" in ok
    assert "no aprobado" in rechazo
    assert len(agente_con_memoria.registro_aprobaciones) == 2
    assert agente_con_memoria.registro_aprobaciones[0]["aprobado"] is True
    assert agente_con_memoria.registro_aprobaciones[1]["aprobado"] is False


def test_esperar_aprobacion_lee_entrada_y_maneja_timeout():
    with patch("builtins.input", return_value="s"):
        assert agente_con_memoria.esperar_aprobacion("¿Aprobar?", tiempo_limite_segundos=2) is True
    with patch("builtins.input", return_value="n"):
        assert agente_con_memoria.esperar_aprobacion("¿Aprobar?", tiempo_limite_segundos=2) is False


def test_obtener_historial_aisla_sesiones_por_contrato():
    agente_con_memoria.historiales.clear()
    h1 = agente_con_memoria.obtener_historial("CTR-2026-014")
    h2 = agente_con_memoria.obtener_historial("CTR-2026-021")

    h1.add_user_message("Revisar multa de 2 UF")
    assert len(agente_con_memoria.obtener_historial("CTR-2026-014").messages) == 1
    assert len(h2.messages) == 0


def test_registrar_traza_escribe_jsonl(tmp_path):
    accion = Mock()
    accion.tool = "calcular_multa_sla"
    accion.tool_input = {"horas_indisponibilidad": 8, "multa_uf_por_hora": 2}
    resultado_falso = {
        "intermediate_steps": [(accion, "Multa aplicable: 10.00 UF")],
        "output": "La multa aplicable es de 10 UF.",
    }
    ruta = tmp_path / "trazas.jsonl"

    agente_con_memoria.registrar_traza("CTR-2026-014", "Calcula la multa", resultado_falso, str(ruta))

    linea = json.loads(ruta.read_text(encoding="utf-8").strip())
    assert linea["session_id"] == "CTR-2026-014"
    assert linea["acciones"][0]["herramienta"] == "calcular_multa_sla"
    assert linea["respuesta_final"] == "La multa aplicable es de 10 UF."


# ---------- Similitud de embeddings y opciones de tuning ----------

def test_similitud_coseno_vectores():
    assert prueba_embeddings.similitud_coseno([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert prueba_embeddings.similitud_coseno([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert prueba_embeddings.similitud_coseno([0.0, 0.0], [1.0, 1.0]) == 0.0


def test_listar_opciones_tuning_expone_modos_y_peft():
    opciones = tuning_opciones.listar_opciones_tuning()
    assert any("PEFT" in m for m in opciones["modos"])
    assert len(opciones["tamanios_adapter"]) > 0
    assert set(opciones["hiperparametros"]) == {"epoch_count", "learning_rate_multiplier", "batch_size"}

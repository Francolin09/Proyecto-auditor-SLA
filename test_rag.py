import json
from unittest.mock import MagicMock, Mock, patch

import pytest
from langchain_core.documents import Document

from src import rag_indexer
from src import evaluador_rag
from src import registro_rag


# ---------- Indexador y formato de citas (src/rag_indexer.py) ----------

def test_formatear_contexto_numera_y_extrae_citas_con_seccion():
    chunks = [
        Document(
            page_content="## 3. Multas exigibles en contratos con SLA\nEl tope no puede ser inferior al 15%.",
            metadata={"fuente": "manual_politicas_compra.txt", "seccion": "3. Multas exigibles en contratos con SLA"},
        ),
        Document(
            page_content="## 6. Plazo de pago\nFacturas a 30 días corridos.",
            metadata={"fuente": "manual_politicas_compra.txt"},
        ),
    ]

    contexto, citas = rag_indexer.formatear_contexto(chunks)

    assert "[1] ## 3. Multas exigibles" in contexto
    assert "[2] ## 6. Plazo de pago" in contexto
    assert citas[1] == "manual_politicas_compra.txt - 3. Multas exigibles en contratos con SLA"
    assert citas[2] == "manual_politicas_compra.txt"


def test_agregar_documentos_asigna_ids_estables_con_prefijo():
    vs_falso = Mock()
    documentos = rag_indexer.cargar_manual()

    ids = rag_indexer.agregar_documentos(
        vectorstore=vs_falso,
        nuevos_textos=documentos,
        prefijo_id="politica",
        chunk_size=rag_indexer.CHUNK_SIZE,
        chunk_overlap=rag_indexer.CHUNK_OVERLAP,
        es_documento=True,
    )

    assert ids == [f"politica_{i}" for i in range(9)]
    vs_falso.add_documents.assert_called_once()
    kwargs = vs_falso.add_documents.call_args.kwargs
    assert kwargs["ids"] == ids
    assert len(kwargs["documents"]) == 9


def test_eliminar_por_ids_delega_en_vector_store():
    vs_falso = Mock()
    rag_indexer.eliminar_por_ids(vs_falso, ["politica_0", "politica_1"])
    vs_falso.delete.assert_called_once_with(ids=["politica_0", "politica_1"])


def test_buscar_similares_devuelve_resultados_con_score():
    doc = Document(page_content="Tope mínimo de 15%", metadata={"fuente": "manual_politicas_compra.txt"})
    vs_falso = Mock()
    vs_falso.similarity_search_with_score.return_value = [(doc, 0.1234)]

    resultados = rag_indexer.buscar_similares(vs_falso, "¿Cuál es el tope de multa?", k=1)

    vs_falso.similarity_search_with_score.assert_called_once_with(query="¿Cuál es el tope de multa?", k=1)
    assert resultados == [(doc, 0.1234)]


# ---------- Métricas de evaluación RAG (src/evaluador_rag.py) ----------

def test_precision_recall_f1_at_k():
    recuperados = ["politica_2", "politica_5", "politica_0"]
    relevantes = {"politica_2"}

    p = evaluador_rag.precision_at_k(recuperados, relevantes)
    r = evaluador_rag.recall_at_k(recuperados, relevantes)
    f1 = evaluador_rag.f1_score(p, r)

    assert p == pytest.approx(1 / 3)
    assert r == pytest.approx(1.0)
    assert f1 == pytest.approx(0.5)


def test_metricas_rag_casos_borde():
    assert evaluador_rag.precision_at_k([], {"politica_0"}) == 0.0
    assert evaluador_rag.recall_at_k(["politica_0"], set()) is None
    assert evaluador_rag.f1_score(0.0, None) == 0.0
    assert evaluador_rag.f1_score(0.0, 0.0) == 0.0


def test_evaluar_recuperacion_y_guardar_reporte(tmp_path):
    chunk_acertado = Document(page_content="Tope 15%", metadata={"fuente": "manual_politicas_compra.txt"})
    chunk_acertado.id = "politica_2"
    chunk_otro = Document(page_content="Otra sección", metadata={"fuente": "manual_politicas_compra.txt"})
    chunk_otro.id = "politica_7"

    retriever_falso = Mock()
    retriever_falso.invoke.return_value = [chunk_acertado, chunk_otro]

    casos = [
        {"pregunta": "¿Qué tope exige la política en un SLA?", "ids_relevantes": {"politica_2"}},
        {"pregunta": "Pregunta fuera del manual", "ids_relevantes": set()},
    ]
    resultados = evaluador_rag.evaluar_recuperacion(retriever_falso, casos, k=2)

    assert resultados[0]["precision"] == pytest.approx(0.5)
    assert resultados[0]["recall"] == pytest.approx(1.0)
    assert resultados[0]["f1"] == pytest.approx(2 / 3)
    assert resultados[1]["recall"] is None

    ruta = tmp_path / "reporte_rag.txt"
    evaluador_rag.guardar_reporte(str(ruta), resultados, k=2, chunk_size=500, chunk_overlap=50)
    texto = ruta.read_text(encoding="utf-8")
    assert "P = 0.50 | R=1.00 | F1 = 0.67" in texto
    assert "R=n/a" in texto


# ---------- Registro de latencia y costo RAG (src/registro_rag.py) ----------

def test_medir_registra_tiempo_de_etapa():
    tiempos = {}
    with registro_rag.medir(tiempos, "etapa_prueba"):
        _ = sum(range(1000))
    assert "etapa_prueba" in tiempos
    assert tiempos["etapa_prueba"] >= 0.0


def test_calcular_costo_rag():
    # 1.000.000 tokens entrada ($0.75) + 1.000.000 tokens salida ($3.75) = $4.50
    assert registro_rag.calcular_costo(1_000_000, 1_000_000) == pytest.approx(4.5)


def test_registrar_consulta_y_guardar_jsonl(tmp_path):
    chunk = Document(
        page_content="## 3. Multas exigibles\nEl tope mínimo es 15%.",
        metadata={"fuente": "manual_politicas_compra.txt", "seccion": "3. Multas exigibles"},
    )
    retriever_falso = Mock()
    retriever_falso.invoke.return_value = [chunk]
    vs_falso = Mock()
    vs_falso.as_retriever.return_value = retriever_falso

    respuesta_llm = MagicMock()
    respuesta_llm.content = [{"type": "text", "text": "No cumple: el tope mínimo es 15% [1]."}]
    respuesta_llm.usage_metadata = {"input_tokens": 200, "output_tokens": 20, "total_tokens": 220}

    with patch("src.registro_rag.ChatGoogleGenerativeAI") as clase_modelo:
        clase_modelo.return_value.invoke.return_value = respuesta_llm
        reg = registro_rag.registrar_consulta(
            vs_falso,
            "Un SLA tiene tope de 10%. ¿Cumple la política?",
            k=2,
        )

    vs_falso.as_retriever.assert_called_once_with(search_kwargs={"k": 2})
    assert reg["trace_id"].startswith("trace-")
    assert reg["respuesta_generada"] == "No cumple: el tope mínimo es 15% [1]."
    assert reg["citas_disponibles"][1].startswith("manual_politicas_compra.txt")
    assert set(reg["tiempo_ms"]) == {"embed_y_busqueda", "armado_prompt", "generacion"}
    assert reg["tokens"]["total_tokens"] == 220
    assert float(reg["costo_estimado"]) > 0

    ruta_jsonl = tmp_path / "registro.jsonl"
    registro_rag.guardar_registro_json(reg, str(ruta_jsonl))
    leido = json.loads(ruta_jsonl.read_text(encoding="utf-8").strip())
    assert leido["pregunta"] == "Un SLA tiene tope de 10%. ¿Cumple la política?"

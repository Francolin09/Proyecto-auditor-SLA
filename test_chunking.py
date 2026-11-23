import pytest
from langchain_core.documents import Document
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter

from src.rag_indexer import (
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    cargar_manual,
    obtener_chunks_manual,
    verificar_integridad,
)
from src.evaluador_rag import CASOS_EVALUACION


TEXTO_CLAUSULAS = (
    "El Proveedor garantiza una disponibilidad mensual de 99,5% y pagará una multa "
    "de 2 UF por cada hora adicional de indisponibilidad.\n\n"
    "Los incumplimientos de confidencialidad o de la Ley 19.628 facultan a poner "
    "término inmediato al contrato, sin espera.\n\n"
    "Las multas se descuentan de la factura del mes siguiente previa aprobación "
    "del administrador del contrato."
)


def test_comparacion_chunk_fijo_vs_recursivo():
    splitter_fijo = CharacterTextSplitter(separator=".", chunk_size=110, chunk_overlap=0)
    chunks_fijo = splitter_fijo.split_text(TEXTO_CLAUSULAS)

    splitter_recursivo = RecursiveCharacterTextSplitter(chunk_size=120, chunk_overlap=20)
    chunks_recursivo = splitter_recursivo.split_text(TEXTO_CLAUSULAS)

    assert len(chunks_fijo) >= 3
    assert all(len(c) <= 120 for c in chunks_recursivo)


def test_manual_politicas_queda_en_un_chunk_por_seccion():
    secciones = cargar_manual()
    chunks = obtener_chunks_manual(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)

    assert len(secciones) == 9
    assert len(chunks) == 9
    for chunk in chunks:
        assert len(chunk.page_content) <= CHUNK_SIZE
        assert chunk.page_content.startswith("## ")
        assert chunk.metadata["fuente"] == "manual_politicas_compra.txt"
        assert "seccion" in chunk.metadata


def test_verificar_integridad_detecta_chunk_vacio():
    chunks_invalidos = [
        Document(page_content="## 1. Niveles de aprobación"),
        Document(page_content="   "),
    ]
    with pytest.raises(ValueError):
        verificar_integridad(chunks_invalidos, chunks_invalidos)


def test_ids_de_casos_evaluacion_existen_en_el_manual():
    chunks = obtener_chunks_manual()
    ids_validos = {f"politica_{i}" for i in range(len(chunks))}

    for caso in CASOS_EVALUACION:
        assert caso["ids_relevantes"] <= ids_validos


if __name__ == "__main__":
    chunks = obtener_chunks_manual()
    verificar_integridad(chunks, cargar_manual())
    for i, c in enumerate(chunks):
        print(f"*** politica_{i} ({len(c.page_content)} chars) -> {c.metadata['seccion']} ***")

# Matriz de riesgos del Auditor Inteligente de Contratos, SLAs y Políticas de Compra

def puntaje_riesgo(probabilidad: int, impacto: int) -> int:
    return probabilidad * impacto


def categoria_riesgo(puntaje: int) -> str:
    if puntaje >= 15:
        return "CRITICO"
    if puntaje >= 9:
        return "ALTO"
    if puntaje >= 4:
        return "MEDIO"
    return "BAJO"


def esta_en_el_limite(probabilidad: int, impacto: int) -> bool:
    categoria_actual = categoria_riesgo(puntaje_riesgo(probabilidad, impacto))
    vecinos = [
        (probabilidad + 1, impacto), (probabilidad - 1, impacto),
        (probabilidad, impacto + 1), (probabilidad, impacto - 1),
    ]
    for p2, i2 in vecinos:
        if not (1 <= p2 <= 5 and 1 <= i2 <= 5):
            continue
        if categoria_riesgo(puntaje_riesgo(p2, i2)) != categoria_actual:
            return True
    return False


riesgos = [
    {
        "riesgo": "Inyección de prompt oculta en cláusula de proveedor o documento recuperado",
        "probabilidad": 4,
        "impacto": 4,
        "mitigacion": "Filtro de patrones + delimitación <contexto> (src/prevencion_prompt_inyection.py)",
    },
    {
        "riesgo": "Filtración de cláusulas confidenciales o PII de contratos en logs sin redactar",
        "probabilidad": 3,
        "impacto": 5,
        "mitigacion": "Registrar huella SHA-256 y longitud en vez de contenido (src/logs_rag.py)",
    },
    {
        "riesgo": "Alucinación de políticas de compra sin citar la sección del manual",
        "probabilidad": 3,
        "impacto": 4,
        "mitigacion": "Prompt con citas [n] obligatorias y evaluación Recall@k (src/registro_rag.py, src/evaluador_rag.py)",
    },
    {
        "riesgo": "Descuento en factura de proveedor ejecutado sin supervisión humana",
        "probabilidad": 2,
        "impacto": 5,
        "mitigacion": "Aprobación humana con timeout y registro de auditoría (src/agente_con_memoria.py)",
    },
    {
        "riesgo": "Dataset de cláusulas etiquetadas desbalanceado produce sesgo al clasificar",
        "probabilidad": 3,
        "impacto": 3,
        "mitigacion": "Chequeo de balance por tipo_clausula antes de usar (src/laboratorio_dataset.py)",
    },
    {
        "riesgo": "Error de cálculo de multa SLA o valorización de UF a CLP",
        "probabilidad": 2,
        "impacto": 4,
        "mitigacion": "Herramientas deterministas con Pydantic y mindicador.cl (src/agente_con_herramientas.py)",
    },
    {
        "riesgo": "Respuesta con política de compras obsoleta por chunk no reindexado",
        "probabilidad": 3,
        "impacto": 2,
        "mitigacion": "Actualización incremental del índice con ids explícitos politica_0..8 (src/rag_indexer.py)",
    },
]

for r in riesgos:
    r["puntaje"] = puntaje_riesgo(r["probabilidad"], r["impacto"])
    r["categoria"] = categoria_riesgo(r["puntaje"])
    r["al_limite"] = esta_en_el_limite(r["probabilidad"], r["impacto"])


if __name__ == "__main__":
    print("--- MATRIZ DE RIESGOS (ORDENADA POR PUNTAJE) ---")
    for r in sorted(riesgos, key=lambda x: -x["puntaje"]):
        print(f"{r['categoria']:8} ({r['puntaje']:2}) - {r['riesgo']}")

    print("\n--- ANALISIS DE SENSIBILIDAD (RIESGOS AL LIMITE) ---")
    for r in sorted(riesgos, key=lambda x: -x["puntaje"]):
        marca = "[AL LIMITE]" if r["al_limite"] else ""
        print(f"{r['categoria']:8} ({r['puntaje']:2}) - {r['riesgo']} {marca}")

    # Riesgo de contraste, deliberadamente lejos de cualquier límite
    print()
    print(
        "riesgo de contraste (probabilidad=1, impacto=1):",
        "AL LIMITE" if esta_en_el_limite(1, 1) else "no al limite",
        "- puntaje", puntaje_riesgo(1, 1), categoria_riesgo(puntaje_riesgo(1, 1)),
    )

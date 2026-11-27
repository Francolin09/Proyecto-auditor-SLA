# Decisión técnica: RAG vs. Fine-Tuning (PEFT) en el Auditor de Contratos

## Qué se evaluó

Las tres formas de personalizar el comportamiento del modelo: **RAG**, **tool calling** y **fine-tuning** (completo o PEFT con adaptadores ligeros sobre el modelo congelado). Para el caso PEFT, [`src/laboratorio_dataset.py`](../src/laboratorio_dataset.py) prepara un dataset de cláusulas etiquetadas (`tipo_clausula`, `categoria_riesgo`) y revisa su formato (`validar_dataset`) y su balance entre categorías (`chequear_balance`).

## Decisión para el Auditor

| Necesidad del Auditor | Solución elegida | Justificación |
|---|---|---|
| Consultar el **Manual de Políticas Internas de Compra** y exigir **citas verificables** (`[1]`, `[2]`) | **RAG** (`src/rag_indexer.py` + `src/registro_rag.py`) | Las políticas cambian (topes de UF, niveles de aprobación, leyes). Con RAG basta reindexar `manual_politicas_compra.txt` sin reentrenar, y cada respuesta cita la sección exacta del manual. Un modelo ajustado con fine-tuning puede memorizar reglas viejas y no garantiza citación fiel al documento vigente. |
| Calcular **multas de SLA** y **convertir UF a CLP** | **Tool calling** (`src/agente_con_herramientas.py`) | Son operaciones deterministas y dependen de un dato externo diario (`mindicador.cl`). No deben aprenderse en pesos del modelo. |
| Clasificar cláusulas repetitivas en el esquema JSON (`tipo_clausula`, `categoria_riesgo`, `nivel_riesgo`) | **Prompting + `responseSchema` hoy**; candidato futuro a **PEFT (`ADAPTER_SIZE_FOUR`)** | Si en producción se acumulan cientos de cláusulas históricas revisadas por Fiscalía, un adaptador PEFT permitiría fijar el criterio de clasificación y reducir el largo de los prompts sin tocar el RAG de políticas. |

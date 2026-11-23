# Decisión técnica: RAG vs. Fine-Tuning (PEFT) en el Auditor de Contratos

## Qué se exploró

En [`src/tuning_opciones.py`](../src/tuning_opciones.py) se inspeccionaron las opciones de ajuste fino que expone `google.genai.types`:

- **Modos (`TuningMode`):** `TUNING_MODE_FULL` (reentrenamiento completo) y `TUNING_MODE_PEFT_ADAPTER` (adaptadores ligeros sobre el modelo congelado).
- **Tamaños de adaptador (`AdapterSize`):** `ADAPTER_SIZE_ONE`, `ADAPTER_SIZE_FOUR`, `ADAPTER_SIZE_EIGHT`, `ADAPTER_SIZE_SIXTEEN`, etc.
- **Hiperparámetros (`CreateTuningJobConfig`):** `epoch_count`, `learning_rate_multiplier` y `batch_size`.

## Decisión para el Auditor

| Necesidad del Auditor | Solución elegida | Justificación |
|---|---|---|
| Consultar el **Manual de Políticas Internas de Compra** y exigir **citas verificables** (`[1]`, `[2]`) | **RAG** (`src/rag_indexer.py` + `src/registro_rag.py`) | Las políticas cambian (topes de UF, niveles de aprobación, leyes). Con RAG basta reindexar `manual_politicas_compra.txt` sin reentrenar, y cada respuesta cita la sección exacta del manual. Un modelo ajustado con fine-tuning puede memorizar reglas viejas y no garantiza citación fiel al documento vigente. |
| Calcular **multas de SLA** y **convertir UF a CLP** | **Tool calling** (`src/agente_con_herramientas.py`) | Son operaciones deterministas y dependen de un dato externo diario (`mindicador.cl`). No deben aprenderse en pesos del modelo. |
| Clasificar cláusulas repetitivas en el esquema JSON (`tipo_clausula`, `categoria_riesgo`, `nivel_riesgo`) | **Prompting + `responseSchema` hoy**; candidato futuro a **PEFT (`ADAPTER_SIZE_FOUR`)** | Si en producción se acumulan cientos de cláusulas históricas revisadas por Fiscalía, un adaptador PEFT permitiría fijar el criterio de clasificación y reducir el largo de los prompts sin tocar el RAG de políticas. |

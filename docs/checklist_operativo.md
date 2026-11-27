# Checklist operativo: Auditor Inteligente de Contratos

## 1. Antes de ejecutar (configuración)
- [ ] Entorno virtual `.venv` activado y dependencias instaladas (`pip install -r requirements.txt`).
- [ ] Archivo `.env` creado a partir de `.env.example` con `GEMINI_API_KEY` vigente (nunca versionado en Git).
- [ ] Suite de pruebas unitarias en verde sin red (`python -m pytest -q`).

## 2. Indexación y calidad del RAG
- [ ] `src/manual_politicas_compra.txt` actualizado y segmentado correctamente (`python test_chunking.py`, 9 secciones).
- [ ] Base vectorial `vectorstore_politicas/` indexada con `python src/rag_indexer.py` (verificar 9 chunks en el inventario).
- [ ] Evaluación ejecutada con `python src/evaluador_rag.py` y revisada en `resultados_evaluacion_rag.txt` (`recall@k` y `F1` acordes al corpus).

## 3. Seguridad y control de cambios
- [ ] Filtro de prompt injection activo en `src/enrutamiento.py`, `src/registro_rag.py` y `src/logs_rag.py`.
- [ ] Todo cambio a un prompt de clasificación se registra y aprueba mediante `src/versionado_prompt_langgraph.py`.
- [ ] Acciones de riesgo alto (`aplicar_descuento_factura`) mantienen aprobación humana obligatoria (`docs/limites_autonomia.md`).

## 4. Monitoreo de operación (latencia, costos y trazas)
- [ ] Revisar `registro_latencia_costo_rag.jsonl`: latencia por etapa (`embed_y_busqueda`, `generacion`), citas presentes (`citas_disponibles`) y costo por consulta.
- [ ] Revisar `rag_logs.jsonl`: correlación por `trace_id`, huellas SHA-256 sin texto crudo y consumo de tokens por llamada.
- [ ] Revisar `trazas_agente.jsonl` y `error.log` de forma periódica (semanal o cada 50 interacciones).

## 5. Contingencia
- [ ] Ante respuestas sin cita o caída de precisión: verificar que `vectorstore_politicas/` no esté vacío y reindexar con `src/rag_indexer.py`.
- [ ] Ante errores 429/5xx o fallos de JSON: confirmar que el fallback deriva la cláusula a revisión manual (`requiere_revision_legal: true`) y registrar el caso en `error.log`.

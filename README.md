# Auditor Inteligente de Contratos, SLAs y Políticas de Compra

Proyecto del programa **Especialización en Desarrollo con IA Generativa (Accenture)**. Se construye de forma incremental, bloque a bloque, hasta la aplicación completa que se entrega en el Gate 3.

El Auditor analiza cláusulas de contratos con proveedores (SLAs, multas, plazos, obligaciones legales) usando Gemini, consulta un **Manual de Políticas Internas de Compra** mediante **RAG con citación de fuentes** y expone un **agente con herramientas, memoria por contrato, aprobación humana (HITL) y trazabilidad**.

> Este README describe **solo lo que está implementado hoy**. Lo que viene después está en la sección [Hoja de ruta](#hoja-de-ruta-aún-no-implementado).

## Qué está implementado hoy

| Módulo | Qué hace en el Auditor |
|---|---|
| `src/consumir_gemini.py` | Cliente REST de Gemini (`armar_peticion`, `enviar_peticion`, `extraer_texto`), manejo de errores 401/403/429/5xx, costo por tokens (`calcular_costo`), validación del JSON del auditor (`parsear_respuesta_json`) y consulta del valor de la UF/dólar en [mindicador.cl](https://mindicador.cl/api) (`obtener_indicador_economico`) para valorizar multas en pesos. |
| `cliente.py` | `consultar_modelo` con reintentos y backoff exponencial con jitter (`con_reintento`) y control de costo acumulado de la sesión (`registrar_costo`). |
| `src/prompts/banco.py` | Banco de prompts con salida JSON forzada (`responseSchema`): `clasificar_clausula_riesgo` y `extraer_montos_y_plazos`. |
| `src/consistencia.py` | Ejecuta cada prompt del banco 3 veces y registra cuántas respuestas JSON fueron válidas en `src/prompts/registro_resultados.json`. |
| `src/evaluacion_modelos.py` | Compara latencia y costo de varios modelos Gemini sobre una cláusula de prueba (ver `docs/decision_arquitectura_modelo.md`). |
| `pipeline_limpieza.py` | Limpia y tokeniza fragmentos de contratos (`limpiar_texto`, `tokenizar`, `vectorizar`, `procesar_texto`). |
| `pipeline.py` | Mide la calidad de las respuestas del auditor contra una referencia: `precision`, `cobertura` y `f1`; guarda los resultados en `resultados_metricas.json`. |
| `src/cadena_tres_pasos.py` | Cadena LangChain secuencial de 3 pasos: extracción completa de la cláusula → clasificación y riesgo → reporte JSON validado con `parsear_respuesta_json`. |
| `src/enrutamiento.py` | Flujo con enrutamiento condicional: `RunnablePassthrough.assign` acumula `extraccion` y `clasificacion` → `RunnableBranch` deriva a la rama **Financiero/SLA** o **Legal/Normativo** (o a revisión manual si no se reconoce) → reporte JSON. Incluye `with_fallbacks`, registro de errores en `error.log` (`logging`) y `procesar_mensaje_seguro`. |
| `src/manual_politicas_compra.txt` | Manual de Políticas Internas de Compra y Contratación de Proveedores (9 secciones: niveles de aprobación en UF, cotizaciones mínimas, multas y topes exigibles en SLAs, atrasos, garantías, plazo de pago a 30 días, Ley 19.628, arbitraje CAM Santiago y conflictos de interés). |
| `src/prueba_embeddings.py` | Compara similitud coseno entre frases equivalentes del dominio ("multa por atraso" vs. "penalidad por despacho tardío") con `GoogleGenerativeAIEmbeddings` y búsqueda semántica en Chroma. |
| `src/rag_indexer.py` | Indexa el manual de políticas en Chroma (`vectorstore_politicas/`) con `RecursiveCharacterTextSplitter`, ids estables (`politica_0`…`politica_8`), `verificar_integridad`, `buscar_similares` y `formatear_contexto` con diccionario de citas `[n]`. |
| `src/evaluador_rag.py` | Evalúa el retriever del manual con `precision_at_k`, `recall_at_k` y `f1_score` sobre 7 casos de prueba (`CASOS_EVALUACION`) y guarda `resultados_evaluacion_rag.txt`. |
| `src/registro_rag.py` | Ejecuta consultas RAG obligando a citar `[n]`, mide latencia por etapa con el context manager `@contextmanager medir`, calcula costo con tokens reales y registra en `registro_latencia_costo_rag.jsonl`. |
| `src/agente_con_herramientas.py` | Agente con tool calling (`create_tool_calling_agent` + `AgentExecutor`) y 4 herramientas del dominio: `buscar_politica_compra` (RAG con citas), `calcular_multa_sla` (validada con Pydantic `args_schema`), `convertir_uf_a_clp` (`mindicador.cl`) y `auditar_clausula` (`enrutamiento.py`). |
| `src/agente_con_memoria.py` | Extiende el agente con memoria por contrato (`RunnableWithMessageHistory` + `InMemoryChatMessageHistory`), consulta de estado/historial (`consultar_estado_contrato_detallado`), aprobación humana con timeout para `aplicar_descuento_factura` (`esperar_aprobacion` + `registro_aprobaciones`) y trazas en `trazas_agente.jsonl` (`registrar_traza`). |
| `src/tuning_opciones.py` | Inspecciona modos (`TuningMode`: FULL vs. PEFT), tamaños de adaptador (`AdapterSize`) e hiperparámetros en `google.genai.types` (ver `docs/decision_tuning_vs_rag.md`). |
| `test_cliente.py` | 25 pruebas unitarias con mocks (sin red): cliente HTTP, reintentos, costos, limpieza, validación JSON, métricas e indicador económico. |
| `test_orquestamiento.py` | 8 pruebas con modelo simulado (sin red): rutas financiera, legal y no reconocida, fallback por JSON inválido o caída del modelo, y registro en `error.log`. |
| `test_chunking.py` | 4 pruebas de segmentación del manual de políticas, integridad de chunks y correspondencia con los ids de `CASOS_EVALUACION`. |
| `test_rag.py` | 10 pruebas de formato de citas, indexación con ids estables, métricas `precision@k`/`recall@k`/`F1`, cronometraje por etapa y registro JSONL. |
| `test_agente.py` | 11 pruebas de herramientas del auditor (cálculo de multa SLA con/sin tope, conversión UF→CLP, búsqueda de políticas, auditoría de cláusula), memoria por sesión, aprobación humana (HITL), trazas JSONL, similitud coseno y opciones de tuning. |

Todos los módulos de generación usan el modelo **`gemini-3.1-flash-lite`**, elegido en `docs/decision_arquitectura_modelo.md`, y los embeddings usan **`models/gemini-embedding-001`**.

### Esquema JSON del auditor

| Clave | Tipo | Valores |
|---|---|---|
| `tipo_clausula` | texto | `Financiera`, `SLA`, `Legal`, `Normativa` |
| `categoria_riesgo` | texto | `Financiero/SLA`, `Legal/Normativo` |
| `nivel_riesgo` | texto | `Bajo`, `Medio`, `Alto` |
| `requiere_revision_legal` | booleano | |
| `observaciones` | texto | |
| `partes` | lista de textos | |
| `montos` | lista de `{valor, moneda, concepto}` | `moneda`: `UF`, `USD`, `CLP` |
| `plazos` | lista de `{cantidad, unidad, concepto}` | |
| `resumen_simple` | texto | Resumen sin jerga legal para el analista |

## Cómo empezar

1. Crea o activa el entorno virtual de Python (`.venv`).
2. Instala las dependencias: `pip install -r requirements.txt`.
3. Copia `.env.example` a `.env` y completa tu `GEMINI_API_KEY`.

## Cómo ejecutar

Desde la raíz del proyecto:

```bash
python cliente.py              # auditoría rápida de una cláusula SLA
python pipeline_limpieza.py    # limpieza/tokenización de un fragmento de contrato
python pipeline.py             # métricas de calidad del auditor -> resultados_metricas.json
python src/consumir_gemini.py  # clasificación JSON (tipo_clausula, nivel_riesgo) + latencia y costo
python test_chunking.py        # inspección de los 9 chunks del manual (sin gastar tokens)
```

Desde `src/`:

```bash
cd src
python consistencia.py             # consistencia del banco de prompts -> prompts/registro_resultados.json
python evaluacion_modelos.py       # comparación de modelos
python cadena_tres_pasos.py        # cadena de 3 pasos
python enrutamiento.py             # auditoría con enrutamiento Financiero/SLA vs. Legal/Normativo
python prueba_embeddings.py        # similitud coseno y búsqueda semántica de cláusulas
python rag_indexer.py              # indexa manual_politicas_compra.txt en vectorstore_politicas/
python evaluador_rag.py            # evalúa precision@k, recall@k y F1 -> resultados_evaluacion_rag.txt
python registro_rag.py             # consulta RAG con citas + latencia y costo -> registro_latencia_costo_rag.jsonl
python agente_con_herramientas.py  # agente auditor con 4 herramientas
python agente_con_memoria.py       # agente con memoria por contrato, HITL y trazas -> trazas_agente.jsonl
python tuning_opciones.py          # modos de fine-tuning / PEFT disponibles en el SDK
```

## Pruebas

Con el entorno virtual del proyecto activado (`.venv`):

```bash
python -m pytest -q
```

Las 58 pruebas usan mocks y modelos simulados, por lo que se ejecutan en ~1 segundo, sin red y sin costo.

## Estructura de carpetas

- `src/` : código fuente del Auditor y `manual_politicas_compra.txt`.
- `docs/` : documentación técnica (`decision_arquitectura_modelo.md`, `limites_metrica.md`, `decision_tuning_vs_rag.md`, diagramas).
- `tests/` : reservado para cuando la suite se mueva desde la raíz.
- `requirements.txt` : dependencias de Python del proyecto.
- `.env.example` : plantilla de variables de entorno.
- `.gitignore` : archivos ignorados por Git (`.venv`, `.env`, bases Chroma, logs y registros `.jsonl`).

## Hoja de ruta (aún no implementado)

Estas piezas se agregarán en los próximos bloques del programa:

- Mitigación dedicada de prompt injection con validador de entrada sobre textos de contratos.
- Endpoints HTTP con FastAPI y empaquetado con Docker.

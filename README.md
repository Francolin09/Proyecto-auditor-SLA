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
| `src/prevencion_prompt_inyection.py` | Defensa en 3 capas ante prompt injection: separación de roles (`SystemMessage`/`HumanMessage`), contexto delimitado con `<contexto>` y detección de patrones sospechosos (`detectar_inyeccion`). `enrutamiento.py` la usa para bloquear cláusulas maliciosas antes de llamar al modelo. |
| `src/logs_rag.py` | Logs JSON estructurados del RAG de políticas (`rag_logs.jsonl`) con `trace_id` por consulta (`contextvars`), un `BaseCallbackHandler` que registra retriever y modelo, y huellas SHA-256 (`generar_huella`) en vez del texto crudo. |
| `src/versionado_prompt_langgraph.py` | Registro inmutable de versiones del prompt de clasificación (`RegistroDePrompts`, `diff_prompts`) y un grafo LangGraph que exige aprobación humana (`interrupt` + `Command(resume=...)`) antes de desplegar una nueva versión. |
| `src/laboratorio_dataset.py` | Dataset de cláusulas etiquetadas (`tipo_clausula`, `categoria_riesgo`) como `TuningExample`, con validación de formato (`validar_dataset`) y de balance entre categorías (`chequear_balance`). |
| `src/matriz_riesgos.py` | Matriz de riesgos propia del Auditor con cálculo de `puntaje_riesgo`, clasificación (`CRITICO`/`ALTO`/`MEDIO`/`BAJO`) y análisis de sensibilidad `esta_en_el_limite`. |
| `servicio/` (`main.py`, `esquemas.py`, `errores.py`) | API REST con FastAPI (`GET /health`, `POST /politicas/consultar`, `POST /clausulas/auditar`, `GET /contratos/{codigo_contrato}`, `POST /multas/calcular`), modelos Pydantic, respuestas de error documentadas en OpenAPI (`RespuestaError`) y manejadores uniformes para 400/404/405/422/500. |
| `Dockerfile`, `compose.yml`, `.dockerignore` | Empaquetado de la API en contenedor `python:3.11-slim` con usuario no-root (`app`), `HEALTHCHECK` en `/health` y montaje de `vectorstore_politicas/`. |
| `casos.py`, `cliente_externo.py`, `registrar_pruebas.py` | Tabla compartida de casos (4 válidos y 6 inválidos cubriendo 400, 404, 405 y 422), cliente `httpx` contra el servidor en marcha y generador automático de `docs/registro_pruebas.md`. |
| `test_cliente.py` | 25 pruebas unitarias con mocks (sin red): cliente HTTP, reintentos, costos, limpieza, validación JSON, métricas e indicador económico. |
| `test_orquestamiento.py` | 8 pruebas con modelo simulado (sin red): rutas financiera, legal y no reconocida, fallback por JSON inválido o caída del modelo, y registro en `error.log`. |
| `test_chunking.py` | 4 pruebas de segmentación del manual de políticas, integridad de chunks y correspondencia con los ids de `CASOS_EVALUACION`. |
| `test_rag.py` | 10 pruebas de formato de citas, indexación con ids estables, métricas `precision@k`/`recall@k`/`F1`, cronometraje por etapa y registro JSONL. |
| `test_agente.py` | 11 pruebas de herramientas del auditor (cálculo de multa SLA con/sin tope, conversión UF→CLP, búsqueda de políticas, auditoría de cláusula), memoria por sesión, aprobación humana (HITL), trazas JSONL y similitud coseno. |
| `test_seguridad.py` | 16 pruebas de prompt injection (detección, bloqueo en enrutamiento y RAG, descarte de contexto contaminado), logs JSON con `trace_id`, huellas y tokens, versionado de prompts en LangGraph, dataset de cláusulas y matriz de riesgos. |
| `tests/test_api.py` | 16 pruebas de la API con `TestClient` (sin red ni servidor): tabla completa de `casos.py` (4 válidos + 6 inválidos con 400/404/405/422), citas RAG, enrutamiento, UF→CLP, privacidad 422, error 500 y documentación OpenAPI. |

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

Desde la carpeta `auditor-contratos-sla/`:

```bash
# 1. Crear y activar el entorno virtual (Windows PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Configurar tu llave de API (editar .env con tu GEMINI_API_KEY)
copy .env.example .env

# 4. Verificar que todo funciona sin red ni costo (82 pruebas)
python -m pytest -q
```

## Cómo ejecutar el flujo principal (en orden)

Con el entorno virtual `.venv` activado y desde la raíz `auditor-contratos-sla/`:

```bash
# 1. Indexar el manual de políticas en vectorstore_politicas/ (requerido la primera vez)
python src/rag_indexer.py

# 2. Evaluar precisión y exhaustividad (Recall@3) -> resultados_evaluacion_rag.txt
python src/evaluador_rag.py

# 3. Ejecutar consultas RAG con citas, latencia y costo -> registro_latencia_costo_rag.jsonl
python src/registro_rag.py

# 4. Ejecutar consulta RAG con logs JSON, trace_id y tokens -> rag_logs.jsonl
python src/logs_rag.py
```

### API REST (FastAPI) y Docker

```bash
# Levantar la API localmente (documentación interactiva en http://127.0.0.1:8000/docs)
uvicorn servicio.main:app --reload

# Ejecutar la tabla de casos contra la API levantada (en otra terminal)
python cliente_externo.py

# Validar cobertura de casos y regenerar docs/registro_pruebas.md
python registrar_pruebas.py

# Levantar con Docker Compose
docker compose up --build
```

### Seguridad, gobernanza y agente

```bash
python src/prevencion_prompt_inyection.py  # prueba de bloqueo ante prompt injection
python src/matriz_riesgos.py               # matriz de riesgos y análisis [AL LIMITE]
python src/versionado_prompt_langgraph.py  # versionado de prompts + aprobación humana (LangGraph)
python src/agente_con_memoria.py           # agente con memoria por contrato, HITL y trazas -> trazas_agente.jsonl
```

### Otros scripts del proyecto

```bash
python cliente.py                  # cliente REST con backoff y costo de sesión
python pipeline.py                 # métricas léxicas del auditor -> resultados_metricas.json
python src/enrutamiento.py         # enrutamiento Financiero/SLA vs. Legal/Normativo
python src/laboratorio_dataset.py  # validación y balance del dataset de cláusulas
python test_chunking.py            # inspección de los 9 chunks del manual (sin gastar tokens)
```

*(Solo `consistencia.py` y `evaluacion_modelos.py` se ejecutan entrando primero con `cd src`.)*

## Pruebas

```bash
python -m pytest -q
```

Las 90 pruebas usan mocks, modelos simulados y `TestClient`, por lo que se ejecutan en segundos, sin red y sin costo.

## Estructura de carpetas

- `servicio/` : API FastAPI (`main.py`, `esquemas.py`, `errores.py`).
- `src/` : código fuente del Auditor y `manual_politicas_compra.txt`.
- `docs/` : documentación técnica (`ficha_diseno_funcional.md`, `registro_pruebas.md`, `decision_arquitectura_modelo.md`, `limites_metrica.md`, `decision_tuning_vs_rag.md`, `limites_autonomia.md`, `checklist_operativo.md`, diagramas).
- `tests/` : pruebas de la API (`tests/test_api.py`).
- `requirements.txt` : dependencias de Python del proyecto.
- `.env.example` : plantilla de variables de entorno.
- `.gitignore` : archivos ignorados por Git (`.venv`, `.env`, bases Chroma, logs y registros `.jsonl`).

## Hoja de ruta (aún no implementado)

- Servicio `interfaz` (frontend web) conectado a la API vía `compose.yml`.

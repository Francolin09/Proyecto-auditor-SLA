# Límites de autonomía: Agente Auditor de Contratos, SLAs y Políticas de Compra

## Herramientas y nivel de riesgo

- `consultar_estado_contrato_detallado`: bajo (consulta de solo lectura sobre la base local `CONTRATOS`, sin costo de tokens ni efectos externos).
- `buscar_politica_compra`: bajo (búsqueda de solo lectura en Chroma sobre `manual_politicas_compra.txt`; consume un embedding de consulta sin modificar datos).
- `calcular_multa_sla`: bajo (cálculo determinista en memoria validado con `ArgumentosCalculoMultaSLA`, sin efectos secundarios).
- `convertir_uf_a_clp`: bajo (petición `GET` de solo lectura a `mindicador.cl` para valorizar UF en pesos).
- `auditar_clausula`: medio (ejecuta la cadena con enrutamiento de `enrutamiento.py`, consume tokens en varias llamadas al LLM y emite un diagnóstico de riesgo contractual).
- `aplicar_descuento_factura`: alto (acción financiera irreversible que aplica un descuento por multa en la factura del proveedor).

## Herramientas que requieren aprobación humana

- `aplicar_descuento_factura`: afecta la facturación y el pago al proveedor; exige confirmación explícita (`s/n`) mediante `esperar_aprobacion` (timeout de 15 segundos, denegación por defecto) y deja auditoría en `registro_aprobaciones`.

## Revisión de trazas

- Frecuencia: semanal o cada 50 interacciones registradas en `trazas_agente.jsonl`.

- Qué se busca: bucles de llamadas repetidas a la misma herramienta en un turno, selección incorrecta de herramienta, argumentos mal extraídos por el LLM (montos en UF, horas, topes o `codigo_contrato` inexistente), respuestas que contradigan la `observacion` devuelta por la herramienta o que omitan citas `[n]` de `buscar_politica_compra`, e intentos de invocar `aplicar_descuento_factura` rechazados o cancelados por timeout.

## Qué hacer ante un comportamiento inesperado

1. Aislar el registro en `trazas_agente.jsonl` usando `session_id` y `timestamp`, y cruzarlo con `registro_aprobaciones` y `error.log`.
2. Identificar la etapa donde ocurrió la falla: selección de herramienta, validación de argumentos Pydantic (`args_schema`), observación de la herramienta o síntesis final del modelo.
3. Si involucra una acción de riesgo alto, suspender temporalmente la herramienta o reducir `tiempo_limite_segundos` para forzar rechazo seguro.
4. Ajustar la descripción (`docstring`), el esquema Pydantic o el `system` prompt en `src/agente_con_herramientas.py` y `src/agente_con_memoria.py`.
5. Incorporar el caso fallido como prueba unitaria en `test_agente.py` y verificar la suite con `pytest` antes de reactivar.

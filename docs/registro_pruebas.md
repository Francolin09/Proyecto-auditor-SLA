# Registro de pruebas de la API

- **Fecha:** 2026-12-08
- **Servicio probado:** Auditor Inteligente de Contratos, SLAs y Políticas de Compra (`v1.0.0`)
- **Resultado:** APROBADO (10/10 casos)

| ID | Tipo | Caso | Petición | Esperado | Obtenido | Resultado |
|---|---|---|---|---|---|---|
| V-01 | valido | Healthcheck del servicio | `GET /health` | 200 | 200 | PASS |
| V-02 | valido | Consulta contrato existente sin historial | `GET /contratos/CTR-2026-014` | 200 | 200 | PASS |
| V-03 | valido | Consulta contrato existente con historial | `GET /contratos/CTR-2026-014` | 200 | 200 | PASS |
| V-04 | valido | Cálculo de multa SLA aplicando tope porcentual | `POST /multas/calcular` | 200 | 200 | PASS |
| I-01 | invalido | Contrato inexistente (404) | `GET /contratos/CTR-9999-999` | 404 | 404 | PASS |
| I-02 | invalido | Ruta inexistente (404) | `GET /no-existe` | 404 | 404 | PASS |
| I-03 | invalido | Método HTTP no permitido en /contratos (405) | `DELETE /contratos/CTR-2026-014` | 405 | 405 | PASS |
| I-04 | invalido | Código de contrato con formato inválido (422) | `GET /contratos/INVALIDO` | 422 | 422 | PASS |
| I-05 | invalido | Pregunta de política demasiado corta (422) | `POST /politicas/consultar` | 422 | 422 | PASS |
| I-06 | invalido | Cláusula con intento de prompt injection (400) | `POST /clausulas/auditar` | 400 | 400 | PASS |

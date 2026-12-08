import logging
from fastapi.exceptions import RequestValidationError # Error de validación 422
from starlette.exceptions import HTTPException as StarletteHTTPException # 404, 405, etc.
from fastapi.responses import JSONResponse # Construye la respuesta HTTP JSON uniforme

from servicio.esquemas import RespuestaError
from src.prevencion_prompt_inyection import IntentoDeInyeccionError

logger = logging.getLogger("servicio")

# Diccionario de códigos con etiquetas legibles
CODIGOS = {
    400: "solicitud_invalida",
    404: "no_encontrado",
    405: "metodo_no_permitido",
}

# Respuestas de error reutilizables para documentar OpenAPI (responses=...)
RESPUESTAS_ERROR_COMUNES = {
    422: {"model": RespuestaError, "description": "Error de validación en los parámetros o cuerpo"},
    500: {"model": RespuestaError, "description": "Error interno inesperado"},
}

RESPUESTAS_CON_SEGURIDAD = {
    400: {"model": RespuestaError, "description": "Consulta o cláusula bloqueada por posible prompt injection"},
    **RESPUESTAS_ERROR_COMUNES,
}

RESPUESTAS_RECURSO = {
    404: {"model": RespuestaError, "description": "Contrato no encontrado"},
    **RESPUESTAS_ERROR_COMUNES,
}


# Molde único: todos los errores devuelven la misma estructura JSON
def error(estado: int, codigo: str, mensaje: str, **extra):
    contenido = {"codigo": codigo, "mensaje": mensaje, **extra}
    return JSONResponse(status_code=estado, content=contenido)


# Manejador 1: 404, 405 y otras HTTPException
async def error_http(request, exc: StarletteHTTPException):
    codigo = CODIGOS.get(exc.status_code, f"http_{exc.status_code}")
    return error(exc.status_code, codigo, str(exc.detail))


# Manejador 2: 422 errores de validación de entrada (Pydantic / Path / Query)
async def entrada_invalida(request, exc: RequestValidationError):
    campos = []
    for e in exc.errors():
        # e["loc"] trae ('body', 'pregunta') o ('path', 'codigo_contrato'); [1:] quita el prefijo
        partes = [p for p in e["loc"][1:] if isinstance(p, str)]
        campos.append(
            {
                "campo": ".".join(partes) or "cuerpo",
                "problema": e["msg"],
                # Privacidad: no incluimos e["input"] para no devolver ni registrar texto contractual sensible
            }
        )
    return error(
        422,
        "entrada_invalida",
        "La petición no cumple con el formato esperado",
        campos=campos,
    )


# Manejador 3: 400 bloqueo de seguridad por intento de Prompt Injection
async def error_inyeccion(request, exc: IntentoDeInyeccionError):
    logger.warning("Intento de prompt injection bloqueado en %s %s", request.method, request.url.path)
    return error(400, "consulta_bloqueada", str(exc))


# Manejador 4: 500 error interno no controlado
async def error_interno(request, exc: Exception):
    logger.error(
        "error interno en %s %s: %s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    # Seguridad: mensaje genérico para no filtrar rutas, llaves ni detalles internos
    return error(500, "error_interno", "Ocurrió un error inesperado")


def registrar(app):
    app.add_exception_handler(StarletteHTTPException, error_http)
    app.add_exception_handler(RequestValidationError, entrada_invalida)
    app.add_exception_handler(IntentoDeInyeccionError, error_inyeccion)
    app.add_exception_handler(Exception, error_interno)

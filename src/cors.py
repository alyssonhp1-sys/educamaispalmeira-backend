"""CORS restrito à lista EDUCAMAIS_CORS_ORIGINS.

Sem origens configuradas, nenhuma resposta recebe Access-Control-Allow-Origin.
O curinga '*' não é emitido em hipótese alguma.
"""
from flask import current_app, request

METODOS_PERMITIDOS = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
HEADERS_PERMITIDOS = "Content-Type, X-CSRF-Token, X-CSRFToken"
HEADERS_EXPOSTOS = "Content-Disposition, X-Request-ID"


def _origem_permitida():
    origens = current_app.config.get("EDUCAMAIS_CORS_ORIGINS") or frozenset()
    if not origens:
        return None
    origem = (request.headers.get("Origin") or "").strip().rstrip("/")
    if origem in origens:
        return origem
    return None


def _marcar(response, origem, preflight):
    response.headers["Access-Control-Allow-Origin"] = origem
    response.headers["Access-Control-Allow-Credentials"] = "true"
    response.headers["Vary"] = "Origin"
    if preflight:
        response.headers["Access-Control-Allow-Methods"] = METODOS_PERMITIDOS
        response.headers["Access-Control-Allow-Headers"] = HEADERS_PERMITIDOS
        response.headers["Access-Control-Max-Age"] = "600"
    else:
        response.headers["Access-Control-Expose-Headers"] = HEADERS_EXPOSTOS
    return response


def responder_preflight_cors():
    """Responde o preflight só para origem autorizada. Não abre CORS genérico."""
    if request.method != "OPTIONS":
        return None
    if not request.headers.get("Access-Control-Request-Method"):
        return None
    origem = _origem_permitida()
    if not origem:
        return None
    response = current_app.response_class("", status=204)
    return _marcar(response, origem, preflight=True)


def aplicar_cors(response):
    origem = _origem_permitida()
    if not origem:
        return response
    return _marcar(response, origem, preflight=False)

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def _route(request: Request) -> str:
    """Route template (e.g. /api/v1/indicators/{parcel_id}), never the raw path, so ids stay out of logs."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or "(unmatched)"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        logger.warning("HTTP %d on %s", exc.status_code, _route(request))
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.detail, "status_code": exc.status_code},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning("Validation error on %s", _route(request))
        return JSONResponse(
            status_code=422,
            # ctx may hold the raised exception object (custom validators); render it as text
            content={"error": "Validation error",
                     "detail": jsonable_encoder(exc.errors(), custom_encoder={Exception: str})},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled exception on %s", _route(request), exc_info=True)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"},
        )

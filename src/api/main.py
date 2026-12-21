"""Aplikasi FastAPI: lifespan, middleware request-id, CORS, error terstruktur.

Bentuk error selalu sama:

```json
{"error": {"type": "...", "message": "...", "details": ..., "request_id": "..."}}
```

sehingga klien (UI/Streamlit, skrip QA) tidak perlu membaca dua format berbeda
untuk 4xx dan 5xx. Setiap request mendapat `X-Request-ID` yang juga dipakai di
audit log JSON (`logs/audit.jsonl`).
"""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.audit import write_audit
from src.api.deps import build_state
from src.api.landing import LANDING_HTML
from src.api.simulation import SIMULATION_HTML
from src.api.routes import router
from src.config import get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _error_payload(
    exc_type: str,
    message: str,
    request: Request,
    details: object | None = None,
) -> dict:
    return {
        "error": {
            "type": exc_type,
            "message": message,
            "details": details,
            "request_id": getattr(request.state, "request_id", None),
        }
    }


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger.info("startup: %s v%s (%s)", settings.app_name, settings.app_version, settings.environment)
    build_state(settings)
    yield
    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ERP Hybrid RAG API",
        version=settings.app_version,
        description=(
            "Hybrid retrieval (dense + BM25 + RRF + reranker) dengan jawaban "
            "ber-sitasi, status kepercayaan, dan penolakan eksplisit bila "
            "informasi tidak ada di basis pengetahuan ERP."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.environment != "production" else ["https://erp.internal"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def add_request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4())[:8])
        request.state.request_id = request_id
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:  # noqa: BLE001 - diteruskan ke handler 500
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            write_audit(
                "request_error",
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                latency_ms=elapsed_ms,
            )
            raise

        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-ms"] = f"{elapsed_ms:.1f}"
        logger.info(
            "%s %s -> %s (%.1f ms) req=%s",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
            request_id,
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        write_audit(
            "request_invalid",
            request_id=getattr(request.state, "request_id", None),
            path=request.url.path,
            errors=exc.errors(),
        )
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "validation_error",
                "payload tidak valid",
                request,
                [{"loc": err.get("loc"), "msg": err.get("msg"), "type": err.get("type")} for err in exc.errors()],
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", str(exc.detail), request),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception(request: Request, exc: Exception):  # pragma: no cover
        logger.exception("unhandled error pada %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content=_error_payload("internal_error", "terjadi kesalahan internal", request, type(exc).__name__),
        )

    app.include_router(router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    def root():
        return HTMLResponse(LANDING_HTML)

    @app.get("/simulation", include_in_schema=False)
    def simulation():
        return HTMLResponse(SIMULATION_HTML)

    return app


app = create_app()

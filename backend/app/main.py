from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError
from starlette.responses import JSONResponse

from app.api import router
from app.config import settings
from app.database import engine, missing_tables


logger = logging.getLogger(__name__)


def parse_cors_origins(value: str) -> list[str]:
    origins = []
    for configured_origin in value.split(","):
        origin = configured_origin.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            raise ValueError("CORS_ORIGINS must list explicit origins; wildcard origins are not allowed.")

        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid CORS origin: {configured_origin!r}")
        if origin not in origins:
            origins.append(origin)

    if not origins:
        raise ValueError("CORS_ORIGINS must contain at least one explicit origin.")
    return origins


def health():
    return {"status": "ok"}


def ready():
    try:
        missing = missing_tables(engine)
    except OperationalError:
        logger.exception("Database readiness check failed.")
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "database": "unavailable"},
        )

    if missing:
        logger.error("Database schema is missing required tables: %s", ", ".join(missing))
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "database": "connected",
                "missing_tables": missing,
            },
        )
    return {"status": "ready", "database": "connected"}


async def database_error_handler(request: Request, exc: OperationalError):
    logger.exception(
        "Database operation failed while handling %s %s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "Database temporarily unavailable"},
    )


async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception(
        "Unhandled request error while handling %s %s",
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


def create_app(
    cors_origins: str | None = None,
    seed_catalog_on_startup: bool = False,
) -> CORSMiddleware:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if seed_catalog_on_startup:
            logger.info("Starting required catalog initialization before serving requests.")
            from scripts.seed import run as seed_catalog

            seed_catalog()
            logger.info("Catalog initialization completed.")
        yield

    inner_app = FastAPI(title="CommerceMind AI", lifespan=lifespan)
    inner_app.add_exception_handler(OperationalError, database_error_handler)
    inner_app.add_exception_handler(Exception, unhandled_error_handler)
    inner_app.include_router(router)
    inner_app.get("/health")(health)
    inner_app.get("/health/ready")(ready)

    return CORSMiddleware(
        app=inner_app,
        allow_origins=parse_cors_origins(
            settings.cors_origins if cors_origins is None else cors_origins
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "Idempotency-Key"],
    )


app = create_app(seed_catalog_on_startup=True)

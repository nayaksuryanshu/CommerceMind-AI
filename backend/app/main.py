from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import router
from app.config import settings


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


def create_app(cors_origins: str | None = None) -> FastAPI:
    app = FastAPI(title="CommerceMind AI")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=parse_cors_origins(
            settings.cors_origins if cors_origins is None else cors_origins
        ),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type"],
    )
    app.include_router(router)
    app.get("/health")(health)
    return app


app = create_app()

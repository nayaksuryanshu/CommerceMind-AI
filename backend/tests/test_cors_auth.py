import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import main as main_module
from app.database import Base, get_db
from app.main import create_app, parse_cors_origins

FRONTEND_ORIGIN = "https://commercemind-ai-1.onrender.com"
LOCAL_ORIGIN = "http://localhost:5173"


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_get_db():
        with Session(engine) as db:
            yield db

    app = create_app(f"{FRONTEND_ORIGIN},{LOCAL_ORIGIN}")
    app.app.dependency_overrides[get_db] = override_get_db

    def raise_internal_error():
        raise RuntimeError("private internal failure")

    app.app.add_api_route("/test/unhandled", raise_internal_error, methods=["GET"])
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.app.dependency_overrides.clear()
    engine.dispose()


def test_cors_origins_are_exact_and_normalized():
    assert parse_cors_origins(f" {FRONTEND_ORIGIN}/, {LOCAL_ORIGIN}, {LOCAL_ORIGIN} ") == [
        FRONTEND_ORIGIN,
        LOCAL_ORIGIN,
    ]

    with pytest.raises(ValueError, match="wildcard"):
        parse_cors_origins("*")


def test_auth_preflight_allows_frontend_origin_and_authorization_header(client):
    response = client.options(
        "/api/me",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


def test_registration_preflight_is_handled_without_authentication(client):
    response = client.options(
        "/api/auth/register",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "post" in response.headers["access-control-allow-methods"].lower()
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


def test_checkout_preflight_allows_idempotency_header(client):
    response = client.options(
        "/api/checkout",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "idempotency-key" in response.headers["access-control-allow-headers"].lower()


def test_cors_rejects_unconfigured_origin(client):
    response = client.options(
        "/api/auth/register",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_register_login_and_me_work_with_cors_and_jwt(client):
    origin_headers = {"Origin": FRONTEND_ORIGIN}
    registration = client.post(
        "/api/auth/register",
        headers=origin_headers,
        json={"name": "CORS Test", "email": "cors-test@example.com", "password": "test-password"},
    )
    assert registration.status_code == 201
    assert registration.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    registration_token = registration.json()["access_token"]

    duplicate = client.post(
        "/api/auth/register",
        headers=origin_headers,
        json={"name": "CORS Test", "email": "cors-test@example.com", "password": "test-password"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Email already registered"
    assert duplicate.headers["access-control-allow-origin"] == FRONTEND_ORIGIN

    login = client.post(
        "/api/auth/login",
        headers=origin_headers,
        json={"email": "cors-test@example.com", "password": "test-password"},
    )
    assert login.status_code == 200
    assert login.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    token = login.json()["access_token"]
    assert token
    assert registration_token

    profile = client.get(
        "/api/me",
        headers={**origin_headers, "Authorization": f"Bearer {token}"},
    )
    assert profile.status_code == 200
    assert profile.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert profile.json()["email"] == "cors-test@example.com"

    unauthorized = client.get("/api/me", headers=origin_headers)
    assert unauthorized.status_code == 401
    assert unauthorized.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_invalid_credentials_and_request_validation_have_expected_statuses(client):
    headers = {"Origin": FRONTEND_ORIGIN}
    invalid_login = client.post(
        "/api/auth/login",
        headers=headers,
        json={"email": "unknown@example.com", "password": "wrong-password"},
    )
    assert invalid_login.status_code == 401

    invalid_registration = client.post(
        "/api/auth/register",
        headers=headers,
        json={"name": "Invalid", "email": "not-an-email", "password": "test-password"},
    )
    assert invalid_registration.status_code == 422
    assert invalid_registration.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_cors_headers_wrap_unhandled_error_responses(client, caplog):
    response = client.get(
        "/test/unhandled",
        headers={"Origin": FRONTEND_ORIGIN},
        follow_redirects=False,
    )

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "private internal failure" not in response.text
    assert "Unhandled request error" in caplog.text


def test_registration_database_outage_returns_safe_503_with_cors(client):
    def unavailable_db():
        raise OperationalError("SELECT 1", {}, RuntimeError("database offline"))
        yield

    client.app.app.dependency_overrides[get_db] = unavailable_db
    response = client.post(
        "/api/auth/register",
        headers={"Origin": FRONTEND_ORIGIN},
        json={"name": "Unavailable DB", "email": "db-down@example.com", "password": "test-password"},
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Database temporarily unavailable"}
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_database_readiness_reports_missing_tables(client, monkeypatch):
    empty_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(main_module, "engine", empty_engine)

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["database"] == "connected"
    assert "users" in response.json()["missing_tables"]
    empty_engine.dispose()


def test_database_readiness_succeeds_when_schema_exists(client, monkeypatch):
    ready_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(ready_engine)
    monkeypatch.setattr(main_module, "engine", ready_engine)

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "connected"}
    ready_engine.dispose()

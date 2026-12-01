from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_is_lightweight_and_does_not_require_external_services():
    app = create_app()
    with (
        patch("app.services.vector_store.QdrantClient", side_effect=AssertionError),
        patch("app.services.embeddings.httpx.post", side_effect=AssertionError),
        TestClient(app) as client,
    ):
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

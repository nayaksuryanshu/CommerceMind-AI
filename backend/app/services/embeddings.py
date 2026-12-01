import time
from typing import Any, Sequence

import httpx

from app.config import settings


class EmbeddingError(RuntimeError):
    pass


class EmbeddingService:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        dimensions: int | None = None,
    ):
        self.api_key = settings.gemini_api_key if api_key is None else api_key
        self.base_url = (base_url or settings.gemini_base_url).rstrip("/")
        self.model = settings.embedding_model if model is None else model
        self.dimensions = settings.embedding_dimensions if dimensions is None else dimensions
        if self.dimensions < 1:
            raise ValueError("Embedding dimensions must be positive.")

    def embed_documents(
        self,
        texts: Sequence[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        if not texts:
            return []
        if not self.api_key:
            raise EmbeddingError("GEMINI_API_KEY is required for vector embedding.")
        if any(not text.strip() for text in texts):
            raise ValueError("Embedding inputs must not be empty.")

        payload = {
            "requests": [
                {
                    "model": f"models/{self.model}",
                    "content": {"parts": [{"text": text}]},
                    "taskType": task_type,
                    "outputDimensionality": self.dimensions,
                }
                for text in texts
            ]
        }
        headers = {"x-goog-api-key": self.api_key}
        endpoint = f"{self.base_url}/models/{self.model}:batchEmbedContents"
        timeout = httpx.Timeout(connect=3.0, read=20.0, write=10.0, pool=5.0)

        for attempt in range(3):
            try:
                response = httpx.post(endpoint, headers=headers, json=payload, timeout=timeout)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise EmbeddingError(
                        f"Gemini embedding API returned HTTP {exc.response.status_code}."
                    ) from exc
                time.sleep(2**attempt)
                continue
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise EmbeddingError("Could not reach the Gemini embedding API.") from exc
                time.sleep(2**attempt)
                continue

            try:
                body = response.json()
            except ValueError as exc:
                raise EmbeddingError("Gemini returned an invalid JSON response.") from exc
            return self._parse_response(body, len(texts))

        raise EmbeddingError("Embedding request failed after retries.")

    def _parse_response(self, payload: dict[str, Any], expected_count: int) -> list[list[float]]:
        if not isinstance(payload, dict):
            raise EmbeddingError("Gemini returned an invalid response body.")
        data = payload.get("embeddings")
        if not isinstance(data, list) or len(data) != expected_count:
            raise EmbeddingError("Gemini returned an unexpected number of vectors.")

        vectors: list[list[float] | None] = [None] * expected_count
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise EmbeddingError("Gemini returned an invalid vector record.")
            vector_data = item.get("values")
            vector = vector_data if isinstance(vector_data, list) else None
            if not isinstance(vector, list) or len(vector) != self.dimensions:
                actual = len(vector) if isinstance(vector, list) else "invalid"
                raise EmbeddingError(
                    f"Embedding dimension mismatch: expected {self.dimensions}, got {actual}."
                )
            if any(not isinstance(value, (int, float)) for value in vector):
                raise EmbeddingError("Gemini returned a non-numeric embedding value.")
            vectors[index] = vector

        if any(vector is None for vector in vectors):
            raise EmbeddingError("Gemini response omitted one or more vectors.")
        return [vector for vector in vectors if vector is not None]

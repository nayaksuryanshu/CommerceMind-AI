import hashlib
import re
from collections.abc import Iterable
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue

from app.config import settings
from app.services.embeddings import EmbeddingService


class VectorStore:
    def __init__(self, client: Any | None = None, embedding_service: EmbeddingService | None = None):
        self.client = client if client is not None else QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key or None,
            timeout=10,
        )
        self.embedding_service = embedding_service or EmbeddingService()
        self.dimensions = self.embedding_service.dimensions
        collection_settings = {
            "model": self.embedding_service.model,
            "dimensions": self.dimensions,
            "base_url": self.embedding_service.base_url,
        }
        self.private_collection = build_collection_name("private_purchases", **collection_settings)
        self.public_collection = build_collection_name("public_catalog", **collection_settings)

    def ensure_collections(self):
        existing = {c.name for c in self.client.get_collections().collections}
        for name in (self.private_collection, self.public_collection):
            if name not in existing:
                self.client.create_collection(
                    collection_name=name,
                    vectors_config=VectorParams(size=self.dimensions, distance=Distance.COSINE),
                )
                continue
            info = self.client.get_collection(collection_name=name)
            vector_config = info.config.params.vectors
            vector_size = getattr(vector_config, "size", None)
            if vector_size != self.dimensions:
                raise RuntimeError(
                    f"Qdrant collection {name!r} has dimension {vector_size}; "
                    f"expected {self.dimensions}."
                )

    def upsert_purchase(self, point_id: int, text: str, metadata: dict):
        self.upsert_purchase_documents([(point_id, text, metadata)])

    def upsert_purchase_documents(self, documents: Iterable[tuple[int, str, dict]]) -> int:
        return self._upsert_documents(self.private_collection, documents)

    def upsert_public(self, point_id: int, text: str, metadata: dict):
        self.upsert_public_documents([(point_id, text, metadata)])

    def upsert_public_documents(self, documents: Iterable[tuple[int, str, dict]]) -> int:
        return self._upsert_documents(self.public_collection, documents)

    def _upsert_documents(self, collection_name: str, documents: Iterable[tuple[int, str, dict]]) -> int:
        self.ensure_collections()
        indexed = 0
        batch: list[tuple[int, str, dict]] = []
        for document in documents:
            batch.append(document)
            if len(batch) == 64:
                indexed += self._upsert_batch(collection_name, batch)
                batch = []
        if batch:
            indexed += self._upsert_batch(collection_name, batch)
        return indexed

    def _upsert_batch(self, collection_name: str, batch: list[tuple[int, str, dict]]) -> int:
        vectors = self.embedding_service.embed_documents([text for _, text, _ in batch])
        points = [
            PointStruct(id=point_id, vector=vector, payload={**metadata, "text": text})
            for (point_id, text, metadata), vector in zip(batch, vectors, strict=True)
        ]
        self.client.upsert(collection_name=collection_name, points=points, wait=True)
        return len(points)

    def search_purchases(self, user_id: int, query: str, limit: int = 10) -> list[dict]:
        self.ensure_collections()
        user_filter = Filter(must=[FieldCondition(key="user_id", match=MatchValue(value=user_id))])
        vector = self.embedding_service.embed_documents([query], task_type="RETRIEVAL_QUERY")[0]
        results = self.client.search(
            collection_name=self.private_collection,
            query_vector=vector,
            query_filter=user_filter,
            limit=limit,
        )
        return [r.payload or {} for r in results]

    def search_public(self, query: str, limit: int = 10) -> list[dict]:
        self.ensure_collections()
        vector = self.embedding_service.embed_documents([query], task_type="RETRIEVAL_QUERY")[0]
        results = self.client.search(
            collection_name=self.public_collection,
            query_vector=vector,
            limit=limit,
        )
        return [r.payload or {} for r in results]


def build_collection_name(
    collection_type: str,
    model: str | None = None,
    dimensions: int | None = None,
    base_url: str | None = None,
    prefix: str | None = None,
) -> str:
    model = settings.embedding_model if model is None else model
    dimensions = settings.embedding_dimensions if dimensions is None else dimensions
    base_url = settings.gemini_base_url if base_url is None else base_url
    prefix = settings.qdrant_collection_prefix if prefix is None else prefix
    model_slug = re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")[:32]
    prefix = re.sub(r"[^a-zA-Z0-9_-]+", "_", prefix).strip("_")
    signature = (
        f"{base_url.rstrip('/')}|{model}|{dimensions}"
    )
    version = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:10]
    return (
        f"{prefix}_{collection_type}_{model_slug}_"
        f"{dimensions}_{version}"
    )

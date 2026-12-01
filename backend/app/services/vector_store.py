from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from sentence_transformers import SentenceTransformer
from app.config import settings


class VectorStore:
    def __init__(self):
        self.client = QdrantClient(url=settings.qdrant_url)
        self.encoder = SentenceTransformer(settings.embedding_model)

    def ensure_collections(self):
        existing = {c.name for c in self.client.get_collections().collections}
        for name in ("private_purchases", "public_catalog"):
            if name not in existing:
                self.client.create_collection(name, vectors_config=VectorParams(size=384, distance=Distance.COSINE))

    def embed(self, text: str) -> list[float]:
        return self.encoder.encode(text).tolist()

    def upsert_purchase(self, point_id: int, text: str, metadata: dict):
        self.ensure_collections()
        self.client.upsert(
            "private_purchases",
            points=[PointStruct(id=point_id, vector=self.embed(text), payload={**metadata, "text": text})],
        )

    def search_purchases(self, user_id: int, query: str, limit: int = 10) -> list[dict]:
        user_filter = Filter(must=[FieldCondition(key="user_id", match=MatchValue(value=user_id))])
        results = self.client.search("private_purchases", query_vector=self.embed(query), query_filter=user_filter, limit=limit)
        return [r.payload or {} for r in results]

    def upsert_public(self, point_id: int, text: str, metadata: dict):
        self.ensure_collections()
        self.client.upsert("public_catalog", points=[PointStruct(id=point_id, vector=self.embed(text), payload={**metadata, "text": text})])

    def search_public(self, query: str, limit: int = 10) -> list[dict]:
        results = self.client.search("public_catalog", query_vector=self.embed(query), limit=limit)
        return [r.payload or {} for r in results]

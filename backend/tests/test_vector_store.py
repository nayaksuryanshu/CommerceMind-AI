from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base
from app.models import Category, Order, OrderItem, Product, User
from app.services.embeddings import EmbeddingError, EmbeddingService
from app.services.chat import search_historical_semantic
from app.services.vector_store import VectorStore, build_collection_name


class FakeEmbeddingService:
    def __init__(self, dimensions):
        self.dimensions = dimensions
        self.model = settings.embedding_model
        self.base_url = settings.gemini_base_url

    def embed_documents(self, texts, task_type="RETRIEVAL_DOCUMENT"):
        return [[0.25] * self.dimensions for _ in texts]


class TaskRecordingEmbeddingService(FakeEmbeddingService):
    def __init__(self, dimensions):
        super().__init__(dimensions)
        self.task_types = []

    def embed_documents(self, texts, task_type="RETRIEVAL_DOCUMENT"):
        self.task_types.append(task_type)
        return super().embed_documents(texts, task_type)


class FakeQdrantClient:
    def __init__(self, existing=()):
        self.collections = set(existing)
        self.created = []
        self.upserts = []
        self.search_args = None

    def get_collections(self):
        return SimpleNamespace(
            collections=[SimpleNamespace(name=name) for name in self.collections]
        )

    def create_collection(self, collection_name, vectors_config):
        self.collections.add(collection_name)
        self.created.append((collection_name, vectors_config.size))

    def upsert(self, **kwargs):
        self.upserts.append(kwargs)

    def search(self, **kwargs):
        self.search_args = kwargs
        return [SimpleNamespace(payload={"user_id": 27, "order_item_id": 12})]


def test_embedding_request_uses_configured_model_and_dimensions():
    response = Mock()
    response.json.return_value = {
        "embeddings": [{"values": [0.1, 0.4]}, {"values": [0.2, 0.3]}]
    }
    service = EmbeddingService(
        api_key="test-key",
        base_url="https://generativelanguage.googleapis.com/v1beta",
        model="gemini-embedding-001",
        dimensions=2,
    )

    with patch("app.services.embeddings.httpx.post", return_value=response) as post:
        vectors = service.embed_documents(["first", "second"])

    assert vectors == [[0.1, 0.4], [0.2, 0.3]]
    request = post.call_args.kwargs
    assert request["json"]["requests"][0]["model"] == "models/gemini-embedding-001"
    assert request["json"]["requests"][0]["outputDimensionality"] == 2
    assert request["json"]["requests"][0]["taskType"] == "RETRIEVAL_DOCUMENT"
    assert request["timeout"].connect == 3.0
    assert request["timeout"].read == 20.0
    assert request["headers"]["x-goog-api-key"] == "test-key"
    assert post.call_args.args[0].endswith("/models/gemini-embedding-001:batchEmbedContents")


def test_default_gemini_dimensions_match_qdrant_collection_dimensions(monkeypatch):
    monkeypatch.setattr(settings, "embedding_model", "gemini-embedding-001")
    monkeypatch.setattr(settings, "embedding_dimensions", 768)
    service = EmbeddingService(api_key="test-key")
    client = FakeQdrantClient()
    store = VectorStore(client=client, embedding_service=service)

    store.ensure_collections()

    assert service.model == "gemini-embedding-001"
    assert service.dimensions == 768
    assert [dimension for _, dimension in client.created] == [768, 768]


def test_embedding_rejects_vector_dimension_mismatch():
    response = Mock()
    response.json.return_value = {"embeddings": [{"values": [0.1]}]}
    service = EmbeddingService(api_key="test-key", dimensions=2)

    with patch("app.services.embeddings.httpx.post", return_value=response):
        with pytest.raises(EmbeddingError, match="dimension mismatch"):
            service.embed_documents(["text"])


def test_model_change_uses_new_collection_name():
    old_collection = build_collection_name(
        "private_purchases",
        model="all-MiniLM-L6-v2",
        dimensions=384,
        base_url="https://generativelanguage.googleapis.com/v1beta",
        prefix="commerce_mind",
    )
    new_collection = build_collection_name(
        "private_purchases",
        model="gemini-embedding-001",
        dimensions=768,
        base_url="https://generativelanguage.googleapis.com/v1beta",
        prefix="commerce_mind",
    )

    assert old_collection != new_collection


def test_reindex_creates_versioned_collections_and_preserves_legacy(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", 2)
    client = FakeQdrantClient(existing={"private_purchases", "public_catalog"})
    store = VectorStore(client=client, embedding_service=FakeEmbeddingService(2))

    store.ensure_collections()

    assert {"private_purchases", "public_catalog"}.issubset(client.collections)
    assert len(client.created) == 2
    assert all(size == 2 for _, size in client.created)


def test_private_search_filters_on_authenticated_user(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", 2)
    client = FakeQdrantClient()
    store = VectorStore(client=client, embedding_service=FakeEmbeddingService(2))

    results = store.search_purchases(user_id=27, query="my past purchase")

    assert results == [{"user_id": 27, "order_item_id": 12}]
    user_condition = client.search_args["query_filter"].must[0]
    assert user_condition.key == "user_id"
    assert user_condition.match.value == 27


def test_query_embedding_uses_retrieval_query_task(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", 2)
    client = FakeQdrantClient()
    embeddings = TaskRecordingEmbeddingService(2)
    store = VectorStore(client=client, embedding_service=embeddings)

    store.search_purchases(user_id=27, query="purchase history")

    assert embeddings.task_types == ["RETRIEVAL_QUERY"]


def test_purchase_reindex_batches_vectors_with_matching_dimensions(monkeypatch):
    monkeypatch.setattr(settings, "embedding_dimensions", 2)
    client = FakeQdrantClient(existing={"private_purchases", "public_catalog"})
    store = VectorStore(client=client, embedding_service=FakeEmbeddingService(2))

    indexed = store.upsert_purchase_documents([
        (12, "first purchase", {"user_id": 27, "order_item_id": 12}),
        (13, "second purchase", {"user_id": 27, "order_item_id": 13}),
    ])

    assert indexed == 2
    assert len(client.upserts) == 1
    points = client.upserts[0]["points"]
    assert all(len(point.vector) == 2 for point in points)
    assert points[0].payload["user_id"] == 27


def test_semantic_results_are_reauthorized_against_order_owner(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        owner = User(name="Owner", email="owner@test.local", password_hash="x")
        other = User(name="Other", email="other@test.local", password_hash="x")
        db.add_all([owner, other])
        db.flush()
        category = Category(name="Footwear")
        db.add(category)
        db.flush()
        product = Product(
            category_id=category.id,
            name="Trail shoe",
            description="A trail running shoe",
            price=Decimal("100.00"),
            image_url="shoe.jpg",
            stock=5,
        )
        db.add(product)
        db.flush()
        owner_order = Order(
            user_id=owner.id, status="delivered", total_amount=Decimal("100.00"), shipping_address="A"
        )
        other_order = Order(
            user_id=other.id, status="delivered", total_amount=Decimal("100.00"), shipping_address="B"
        )
        db.add_all([owner_order, other_order])
        db.flush()
        owner_item = OrderItem(
            order_id=owner_order.id,
            product_id=product.id,
            product_name="Trail shoe",
            product_description="A trail running shoe",
            product_image="shoe.jpg",
            quantity=1,
            purchase_price=Decimal("100.00"),
        )
        other_item = OrderItem(
            order_id=other_order.id,
            product_id=product.id,
            product_name="Trail shoe",
            product_description="A trail running shoe",
            product_image="shoe.jpg",
            quantity=1,
            purchase_price=Decimal("100.00"),
        )
        db.add_all([owner_item, other_item])
        db.flush()

        monkeypatch.setattr(settings, "gemini_api_key", "test-key")
        with patch(
            "app.services.vector_store.VectorStore.search_purchases",
            return_value=[
                {"order_item_id": owner_item.id},
                {"order_item_id": other_item.id},
            ],
        ):
            matches = search_historical_semantic(db, owner.id, "similar footwear")

        assert [item.id for item in matches] == [owner_item.id]


def test_semantic_search_falls_back_to_postgres_when_gemini_is_unavailable(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        owner = User(name="Owner", email="fallback@test.local", password_hash="x")
        db.add(owner)
        db.flush()
        category = Category(name="Fallback")
        db.add(category)
        db.flush()
        product = Product(
            category_id=category.id,
            name="Everyday shoe",
            description="Comfortable shoes",
            price=Decimal("100.00"),
            image_url="shoe.jpg",
            stock=5,
        )
        db.add(product)
        db.flush()
        order = Order(
            user_id=owner.id, status="delivered", total_amount=Decimal("100.00"), shipping_address="A"
        )
        db.add(order)
        db.flush()
        item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name="Everyday shoe",
            product_description="Comfortable shoes",
            product_image="shoe.jpg",
            quantity=1,
            purchase_price=Decimal("100.00"),
        )
        db.add(item)
        db.commit()
        monkeypatch.setattr(settings, "gemini_api_key", "test-key")

        with patch(
            "app.services.vector_store.VectorStore.search_purchases",
            side_effect=EmbeddingError("Gemini temporarily unavailable"),
        ):
            matches = search_historical_semantic(db, owner.id, "shoe")

        assert [match.id for match in matches] == [item.id]

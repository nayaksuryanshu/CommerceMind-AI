from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import create_app
from app.models import Category, Product
from app.services import chat as chat_service
from scripts import seed


@pytest.fixture
def commerce_client(monkeypatch, request):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        category = Category(name="Accessories")
        db.add(category)
        db.flush()
        db.add(
            Product(
                category_id=category.id,
                name="Travel Backpack",
                brand="Northstar",
                description="Water resistant everyday backpack",
                price=Decimal("12.50"),
                image_url="https://example.test/backpack.jpg",
                stock=8,
                is_discontinued=False,
            )
        )
        db.add(
            Product(
                category_id=category.id,
                name="Laptop Sleeve",
                description="Padded laptop sleeve for carrying a computer",
                price=Decimal("9.00"),
                image_url="https://example.test/sleeve.jpg",
                stock=6,
                is_discontinued=False,
            )
        )
        db.commit()

    def override_get_db():
        with Session(engine) as db:
            yield db

    monkeypatch.setattr(seed, "engine", engine)
    app = create_app(
        "http://localhost:5173",
        seed_catalog_on_startup=getattr(request, "param", False),
    )
    app.app.dependency_overrides[get_db] = override_get_db
    app.app.state.test_engine = engine
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "groq_api_key", "")

    with TestClient(app) as client:
        yield client
    app.app.dependency_overrides.clear()
    engine.dispose()


def register(client: TestClient, email: str) -> str:
    response = client.post(
        "/api/auth/register",
        json={"name": email.split("@")[0], "email": email, "password": "test-password"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_cart_checkout_order_payment_and_assistant_are_user_scoped(commerce_client):
    client = commerce_client
    first_token = register(client, "first-customer@example.com")
    second_token = register(client, "second-customer@example.com")
    first = {"Authorization": f"Bearer {first_token}"}
    second = {"Authorization": f"Bearer {second_token}"}

    product_response = client.get("/api/products?search=backpack")
    assert product_response.status_code == 200
    product = product_response.json()[0]
    assert product["category"]["name"] == "Accessories"
    assert product["brand"] == "Northstar"
    assert client.get("/api/products?search=northstar").json()[0]["id"] == product["id"]
    assert client.get(f"/api/products/{product['id']}").status_code == 200
    whitespace_search = client.get("/api/products?search=%20%20%20")
    assert whitespace_search.status_code == 200
    assert len(whitespace_search.json()) == 2
    category_products = client.get("/api/products?category=accessories")
    assert category_products.status_code == 200
    assert len(category_products.json()) == 2

    added = client.post(
        "/api/cart",
        headers=first,
        json={"product_id": product["id"], "quantity": 2},
    )
    assert added.status_code == 200
    cart = client.get("/api/cart", headers=first)
    assert cart.status_code == 200
    assert cart.json()[0]["quantity"] == 2
    assert client.get("/api/cart", headers=second).json() == []

    cart_item_id = cart.json()[0]["id"]
    updated = client.patch(
        f"/api/cart/{cart_item_id}",
        headers=first,
        json={"quantity": 3},
    )
    assert updated.status_code == 200
    assert client.patch(
        f"/api/cart/{cart_item_id}",
        headers=second,
        json={"quantity": 1},
    ).status_code == 404

    checkout_headers = {**first, "Idempotency-Key": "checkout-test-key-0001"}
    checkout = client.post(
        "/api/checkout",
        headers=checkout_headers,
        json={
            "shipping_address": "10 Example Street, Test City",
            "payment_method": "simulated",
        },
    )
    assert checkout.status_code == 200, checkout.text
    order = checkout.json()
    assert order["total_amount"] == "37.50"
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 3
    assert client.get("/api/cart", headers=first).json() == []

    retry = client.post(
        "/api/checkout",
        headers=checkout_headers,
        json={
            "shipping_address": "10 Example Street, Test City",
            "payment_method": "simulated",
        },
    )
    assert retry.status_code == 200
    assert retry.json()["id"] == order["id"]
    assert len(client.get("/api/orders", headers=first).json()) == 1
    assert client.get("/api/orders", headers=second).json() == []
    assert client.get(
        f"/api/orders/{order['id']}",
        headers=second,
    ).status_code == 404

    first_payments = client.get("/api/payments", headers=first)
    assert first_payments.status_code == 200
    assert len(first_payments.json()) == 1
    assert first_payments.json()[0]["status"] == "successful"
    assert first_payments.json()[0]["method"] == "simulated"
    assert client.get("/api/payments", headers=second).json() == []

    first_conversation = client.post("/api/conversations", headers=first).json()
    second_conversation = client.post("/api/conversations", headers=second).json()
    answer = client.post(
        f"/api/chat/{first_conversation['id']}",
        headers=first,
        json={"message": "What products have I purchased?"},
    )
    assert answer.status_code == 200, answer.text
    assert "Travel Backpack" in answer.json()["answer"]
    recommendations = client.post(
        f"/api/chat/{first_conversation['id']}",
        headers=first,
        json={"message": "Recommend products based on my previous purchases."},
    )
    assert recommendations.status_code == 200
    recommendation_context = recommendations.json()["answer"].split(
        "Available catalog recommendations:",
        1,
    )[1]
    assert "Laptop Sleeve" in recommendation_context
    assert "Travel Backpack" not in recommendation_context
    latest_order = client.post(
        f"/api/chat/{first_conversation['id']}",
        headers=first,
        json={"message": "Where is my latest order?"},
    )
    assert latest_order.status_code == 200
    assert f"order #{order['id']}" in latest_order.json()["answer"]
    payment_status = client.post(
        f"/api/chat/{first_conversation['id']}",
        headers=first,
        json={"message": "What is my payment status?"},
    )
    assert payment_status.status_code == 200
    assert "successful" in payment_status.json()["answer"]
    spending = client.post(
        f"/api/chat/{first_conversation['id']}",
        headers=first,
        json={"message": "How much have I spent?"},
    )
    assert spending.status_code == 200
    assert "₹37.50" in spending.json()["answer"]

    private_answer = client.post(
        f"/api/chat/{second_conversation['id']}",
        headers=second,
        json={"message": "How much money have I spent?"},
    )
    assert private_answer.status_code == 200
    assert "₹0.00" in private_answer.json()["answer"]
    assert "Travel Backpack" not in private_answer.json()["answer"]

    conversation = client.get(
        f"/api/conversations/{first_conversation['id']}",
        headers=first,
    )
    assert conversation.status_code == 200
    assert [message["role"] for message in conversation.json()["messages"]] == [
        "user",
        "assistant",
    ] * 5
    assert client.get(
        f"/api/conversations/{first_conversation['id']}",
        headers=second,
    ).status_code == 404


@pytest.mark.parametrize("commerce_client", [True], indirect=True)
def test_seeded_catalog_product_supports_cart_checkout_and_simulated_payment(
    commerce_client,
):
    client = commerce_client

    catalog = client.get("/api/products")
    assert catalog.status_code == 200
    assert len(catalog.json()) == 102

    products = client.get("/api/products?search=Aster%20X5%205G%20Smartphone")
    assert products.status_code == 200
    product = products.json()[0]
    assert product["name"] == "Aster X5 5G Smartphone"
    assert product["brand"] == "Aster Mobile"

    token = register(client, "seeded-catalog-customer@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    add_to_cart = client.post(
        "/api/cart",
        headers=headers,
        json={"product_id": product["id"], "quantity": 1},
    )
    assert add_to_cart.status_code == 200
    cart = client.get("/api/cart", headers=headers)
    assert cart.status_code == 200
    assert cart.json()[0]["product"]["name"] == product["name"]

    checkout = client.post(
        "/api/checkout",
        headers={**headers, "Idempotency-Key": "seeded-catalog-checkout-0001"},
        json={"shipping_address": "10 Example Street, Test City"},
    )
    assert checkout.status_code == 200, checkout.text
    order = checkout.json()
    assert order["items"][0]["product_name"] == product["name"]
    payments = client.get("/api/payments", headers=headers)
    assert payments.status_code == 200
    assert payments.json()[0]["amount"] == order["total_amount"]
    assert payments.json()[0]["status"] == "successful"
    assert payments.json()[0]["method"] == "simulated"


def test_checkout_rejects_empty_or_out_of_stock_cart(commerce_client):
    client = commerce_client
    token = register(client, "stock-customer@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    product = client.get("/api/products?search=backpack").json()[0]

    empty_checkout = client.post(
        "/api/checkout",
        headers={**headers, "Idempotency-Key": "empty-cart-checkout-0001"},
        json={"shipping_address": "10 Example Street"},
    )
    assert empty_checkout.status_code == 400

    add_overstock = client.post(
        "/api/cart",
        headers=headers,
        json={"product_id": product["id"], "quantity": 9},
    )
    assert add_overstock.status_code == 409


def test_checkout_stock_conflict_rolls_back_order_inventory_and_cart(commerce_client):
    client = commerce_client
    token = register(client, "stock-conflict@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    product = client.get("/api/products?search=backpack").json()[0]
    client.post(
        "/api/cart",
        headers=headers,
        json={"product_id": product["id"], "quantity": 2},
    )

    with Session(client.app.app.state.test_engine) as db:
        db.query(Product).filter(Product.id == product["id"]).update({"stock": 1})
        db.commit()

    checkout = client.post(
        "/api/checkout",
        headers={**headers, "Idempotency-Key": "stock-conflict-key-0001"},
        json={"shipping_address": "10 Example Street"},
    )

    assert checkout.status_code == 409
    assert client.get("/api/cart", headers=headers).json()[0]["quantity"] == 2
    assert client.get("/api/orders", headers=headers).json() == []
    assert client.get("/api/payments", headers=headers).json() == []


def test_groq_outage_falls_back_to_verified_database_facts(
    commerce_client,
    monkeypatch,
):
    def unavailable_groq(**_kwargs):
        raise RuntimeError("temporary provider outage")

    monkeypatch.setattr(chat_service, "Groq", unavailable_groq)
    monkeypatch.setattr(settings, "groq_api_key", "test-placeholder")
    client = commerce_client
    token = register(client, "assistant-fallback@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    conversation = client.post("/api/conversations", headers=headers).json()

    response = client.post(
        f"/api/chat/{conversation['id']}",
        headers=headers,
        json={"message": "How much money have I spent?"},
    )

    assert response.status_code == 200
    assert "₹0.00" in response.json()["answer"]

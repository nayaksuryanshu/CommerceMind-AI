from datetime import datetime, timedelta, timezone
from decimal import Decimal
import logging

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.auth import verify_password
from app.database import Base
from app.models import Category, Order, OrderItem, Payment, Product, User
from scripts import seed
from scripts.catalog_data import CATEGORY_IMAGES, PRODUCT_COUNT, PRODUCTS_BY_CATEGORY


def _sqlite_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return engine


def test_catalog_seed_is_idempotent_and_preserves_existing_commerce_data(
    monkeypatch,
    caplog,
):
    engine = _sqlite_engine()
    with Session(engine) as db:
        category = Category(name="Shoes")
        user = User(name="Existing", email="existing@example.test", password_hash="hash")
        db.add_all([category, user])
        db.flush()
        db.add(
            Product(
                category_id=category.id,
                name="Runner Pro",
                description="Existing product",
                price=Decimal("100.00"),
                image_url="existing.jpg",
                stock=3,
            )
        )
        db.add(
            Order(
                user_id=user.id,
                status="processing",
                total_amount=Decimal("100.00"),
                shipping_address="Existing address",
            )
        )
        db.commit()

    monkeypatch.setattr(seed, "engine", engine)
    with caplog.at_level(logging.INFO, logger="scripts.seed"):
        seed.run()
        seed.run()
    with Session(engine) as db:
        second_counts = (db.query(Category).count(), db.query(Product).count())
        seeded_names = {
            product.name
            for product in db.query(Product).filter(
                Product.name.in_(
                    [row[0] for rows in PRODUCTS_BY_CATEGORY.values() for row in rows]
                )
            )
        }
        assert db.query(User).filter_by(email="existing@example.test").count() == 1
        assert db.query(Order).count() == 1
        assert db.query(Product).filter_by(name="Runner Pro").count() == 1

    assert second_counts == (11, PRODUCT_COUNT + 1)
    assert PRODUCT_COUNT == 100
    assert len(seeded_names) == PRODUCT_COUNT
    assert len(PRODUCTS_BY_CATEGORY) == 10
    assert set(CATEGORY_IMAGES) == set(PRODUCTS_BY_CATEGORY)
    assert "inserted_products=100" in caplog.text
    assert "existing_catalog_products=0" in caplog.text
    assert "inserted_products=0" in caplog.text
    assert "existing_catalog_products=100" in caplog.text
    assert "total_products=101" in caplog.text
    engine.dispose()


def test_demo_seed_creates_twelve_month_history_idempotently(monkeypatch):
    engine = _sqlite_engine()
    with Session(engine) as db:
        db.add(
            User(
                name="Existing demo customer",
                email=seed.DEMO_CUSTOMERS[0][1],
                password_hash="keep-this-password-hash",
            )
        )
        db.commit()
    monkeypatch.setattr(seed, "engine", engine)

    demo_password = "a-safe-demo-password-123"
    seed.run(include_demo_data=True, demo_password=demo_password)
    with Session(engine) as db:
        first_counts = (
            db.query(User).count(),
            db.query(Order).count(),
            db.query(OrderItem).count(),
            db.query(Payment).count(),
        )
        existing_customer = db.query(User).filter_by(email=seed.DEMO_CUSTOMERS[0][1]).one()
        orders = db.query(Order).filter(Order.checkout_key.like("demo-history-%")).all()
        payments = db.query(Payment).all()
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        assert existing_customer.password_hash == "keep-this-password-hash"
        assert len(orders) == 60
        assert all(now - timedelta(days=370) <= order.created_at <= now for order in orders)
        assert {order.status for order in orders} >= {"delivered", "shipped", "processing", "cancelled"}
        assert {payment.status for payment in payments} >= {"successful", "pending", "refunded", "failed"}
        assert all(payment.method == "simulated" for payment in payments)

    seed.run(include_demo_data=True, demo_password=demo_password)
    with Session(engine) as db:
        second_counts = (
            db.query(User).count(),
            db.query(Order).count(),
            db.query(OrderItem).count(),
            db.query(Payment).count(),
        )
        customer = db.query(User).filter_by(email=seed.DEMO_CUSTOMERS[1][1]).one()
        assert verify_password(demo_password, customer.password_hash)
        assert db.query(Payment.order_id).distinct().count() == 60

    assert first_counts == second_counts == (5, 60, 120, 60)
    engine.dispose()


def test_demo_seed_requires_explicit_strong_password(monkeypatch):
    monkeypatch.delenv("DEMO_CUSTOMER_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="DEMO_CUSTOMER_PASSWORD"):
        seed.run(include_demo_data=True)

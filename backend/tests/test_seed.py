from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Category, Order, Product, User
from scripts import seed


def test_demo_seed_is_idempotent_and_preserves_existing_commerce_data(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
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
    seed.run()
    with Session(engine) as db:
        first_counts = (db.query(Category).count(), db.query(Product).count())
    seed.run()
    with Session(engine) as db:
        second_counts = (db.query(Category).count(), db.query(Product).count())
        assert db.query(User).filter_by(email="existing@example.test").count() == 1
        assert db.query(Order).count() == 1
        assert db.query(Product).filter_by(name="Runner Pro").count() == 1

    assert first_counts == second_counts
    engine.dispose()

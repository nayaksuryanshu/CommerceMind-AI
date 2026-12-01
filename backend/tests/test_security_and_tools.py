from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import Base
from app.models import User, Category, Product, Order, OrderItem, Payment, Cart
from app.auth import hash_password, verify_password, create_token
from app.services.chat import get_user_orders, get_order_details, get_payment_history, calculate_total_spending


def make_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine


def test_password_and_jwt_helpers():
    digest = hash_password("test-password")
    assert verify_password("test-password", digest)
    assert create_token(42)


def test_private_tools_reject_cross_user_orders_and_payments():
    engine = make_db()
    with Session(engine) as db:
        first = User(name="First", email="first@test.local", password_hash="x")
        second = User(name="Second", email="second@test.local", password_hash="x")
        db.add_all([first, second])
        db.flush()
        category = Category(name="Shoes")
        db.add(category)
        db.flush()
        product = Product(category_id=category.id, name="Runner", description="Running shoe",
                          price=Decimal("1500.00"), image_url="shoe.jpg", stock=10)
        db.add(product)
        db.flush()
        first_order = Order(user_id=first.id, status="delivered", total_amount=Decimal("1500.00"), shipping_address="A")
        second_order = Order(user_id=second.id, status="processing", total_amount=Decimal("2000.00"), shipping_address="B")
        db.add_all([first_order, second_order])
        db.flush()
        db.add_all([
            OrderItem(order_id=first_order.id, product_id=product.id, product_name="Runner",
                      product_description="Running shoe", product_image="shoe.jpg", quantity=1,
                      purchase_price=Decimal("1500.00")),
            OrderItem(order_id=second_order.id, product_id=product.id, product_name="Runner",
                      product_description="Running shoe", product_image="shoe.jpg", quantity=1,
                      purchase_price=Decimal("2000.00")),
            Payment(order_id=first_order.id, user_id=first.id, amount=Decimal("1500.00"), status="successful", method="simulated"),
            Payment(order_id=second_order.id, user_id=second.id, amount=Decimal("2000.00"), status="failed", method="simulated"),
        ])
        db.commit()

        assert len(get_user_orders(db, first.id)) == 1
        assert get_order_details(db, first.id, first_order.id) is not None
        assert get_order_details(db, first.id, second_order.id) is None
        assert len(get_payment_history(db, first.id)) == 1
        assert calculate_total_spending(db, first.id) == Decimal("1500")
        assert calculate_total_spending(db, second.id) == Decimal("0")

from datetime import datetime
from decimal import Decimal
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from groq import Groq
from app.config import settings
from app.models import Conversation, Message, Order, OrderItem, Payment, Product


def get_user_orders(db: Session, user_id: int, limit: int = 10):
    return db.query(Order).filter(Order.user_id == user_id).order_by(Order.created_at.desc()).limit(limit).all()


def get_order_details(db: Session, user_id: int, order_id: int):
    return db.query(Order).filter(Order.id == order_id, Order.user_id == user_id).first()


def get_payment_history(db: Session, user_id: int):
    return db.query(Payment).filter(Payment.user_id == user_id).order_by(Payment.created_at.desc()).all()


def calculate_total_spending(db: Session, user_id: int, year: int | None = None) -> Decimal:
    query = db.query(func.coalesce(func.sum(Payment.amount), 0)).filter(Payment.user_id == user_id, Payment.status == "successful")
    if year:
        query = query.filter(func.extract("year", Payment.created_at) == year)
    return Decimal(str(query.scalar() or 0))


def search_historical(db: Session, user_id: int, query: str):
    text = f"%{query.lower()}%"
    return db.query(OrderItem).join(Order).filter(
        Order.user_id == user_id,
        or_(func.lower(OrderItem.product_name).like(text), func.lower(OrderItem.product_description).like(text)),
    ).order_by(OrderItem.purchase_date.desc()).all()


def recommend_products(db: Session, query: str, limit: int = 6):
    return db.query(Product).filter(Product.is_discontinued == False, Product.stock > 0).filter(
        or_(func.lower(Product.name).contains(query.lower()), func.lower(Product.description).contains(query.lower()))
    ).limit(limit).all()

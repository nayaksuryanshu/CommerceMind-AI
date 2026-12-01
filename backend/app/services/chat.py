from datetime import datetime
from decimal import Decimal
import logging

from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from groq import Groq
from app.config import settings
from app.models import Conversation, Message, Order, OrderItem, Payment, Product

logger = logging.getLogger(__name__)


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


def search_historical_semantic(db: Session, user_id: int, query: str, limit: int = 10):
    if not settings.gemini_api_key:
        return search_historical(db, user_id, query)

    from app.services.vector_store import VectorStore
    from app.services.embeddings import EmbeddingError

    try:
        matches = VectorStore().search_purchases(user_id, query, limit=limit)
    except (EmbeddingError, ResponseHandlingException, UnexpectedResponse):
        logger.exception("Gemini/Qdrant retrieval failed; falling back to PostgreSQL search.")
        return search_historical(db, user_id, query)
    item_ids = [match.get("order_item_id") for match in matches if match.get("order_item_id") is not None]
    if not item_ids:
        return search_historical(db, user_id, query)

    rows = db.query(OrderItem).join(Order).filter(
        Order.user_id == user_id,
        OrderItem.id.in_(item_ids),
    ).all()
    rows_by_id = {item.id: item for item in rows}
    return [rows_by_id[item_id] for item_id in item_ids if item_id in rows_by_id]


def recommend_products(db: Session, query: str, limit: int = 6):
    return db.query(Product).filter(Product.is_discontinued == False, Product.stock > 0).filter(
        or_(func.lower(Product.name).contains(query.lower()), func.lower(Product.description).contains(query.lower()))
    ).limit(limit).all()

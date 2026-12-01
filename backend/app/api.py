import random
import logging
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.auth import get_current_user, hash_password, verify_password, create_token
from app.config import settings
from app.database import get_db
from app.models import User, Category, Product, Cart, CartItem, Order, OrderItem, Payment, Conversation, Message
from app.schemas import *
from app.services.chat import *

router = APIRouter(prefix="/api")
logger = logging.getLogger(__name__)


@router.post("/auth/register", response_model=TokenResponse, status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == str(data.email)).first():
        raise HTTPException(409, "Email already registered")
    user = User(name=data.name, email=str(data.email), password_hash=hash_password(data.password))
    try:
        db.add(user)
        db.flush()
        db.add(Cart(user_id=user.id))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_violation(exc):
            raise HTTPException(409, "Email already registered") from exc
        raise
    return TokenResponse(access_token=create_token(user.id))


@router.post("/auth/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == str(data.email)).first()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return TokenResponse(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(data: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    return [{"id": c.id, "name": c.name} for c in db.query(Category).all()]


@router.get("/products")
def products(category: str | None = None, search: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Product)
    if category:
        query = query.join(Category).filter(Category.name == category)
    if search:
        query = query.filter(func.lower(Product.name).contains(search.lower()))
    return query.all()


@router.get("/products/{product_id}")
def product_detail(product_id: int, db: Session = Depends(get_db)):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    return product


@router.get("/cart")
def get_cart(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if not cart:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.commit()
    return [{
        "id": item.id, "product": item.product, "quantity": item.quantity, "variant": item.variant
    } for item in cart.items]


@router.post("/cart")
def add_cart(data: CartItemRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if not cart:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    item = db.query(CartItem).filter(CartItem.cart_id == cart.id, CartItem.product_id == data.product_id, CartItem.variant == data.variant).first()
    if item:
        item.quantity += data.quantity
    else:
        db.add(CartItem(cart_id=cart.id, product_id=data.product_id, quantity=data.quantity, variant=data.variant))
    db.commit()
    return {"ok": True}


@router.delete("/cart/{item_id}")
def delete_cart_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.query(CartItem).join(Cart).filter(CartItem.id == item_id, Cart.user_id == user.id).first()
    if not item:
        raise HTTPException(404, "Cart item not found")
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.post("/checkout")
def checkout(
    data: CheckoutRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if not cart or not cart.items:
        raise HTTPException(400, "Cart is empty")
    total = sum((item.product.price * item.quantity for item in cart.items), 0)
    order = Order(user_id=user.id, status="processing", total_amount=total, shipping_address=data.shipping_address)
    db.add(order)
    db.flush()
    for item in cart.items:
        db.add(OrderItem(order_id=order.id, product_id=item.product_id, product_name=item.product.name,
                         product_description=item.product.description, product_image=item.product.image_url,
                         quantity=item.quantity, purchase_price=item.product.price, variant=item.variant))
        item.product.stock -= item.quantity
    payment_status = "failed" if random.random() < 0.08 else "successful"
    db.add(Payment(order_id=order.id, user_id=user.id, amount=total, status=payment_status, method=data.payment_method))
    for item in list(cart.items):
        db.delete(item)
    db.commit()
    db.refresh(order)
    purchase_documents = []
    for item in order.items:
        text = (
            f"{item.product_name}: {item.product_description}. Purchased for "
            f"{item.purchase_price} on {item.purchase_date}. Quantity {item.quantity}. "
            f"Variant {item.variant or 'standard'}."
        )
        purchase_documents.append((
            item.id,
            text,
            {
                "user_id": order.user_id,
                "order_id": order.id,
                "order_item_id": item.id,
                "product_id": item.product_id,
                "document_type": "purchase",
                "purchase_date": str(item.purchase_date),
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
            },
        ))
    if settings.gemini_api_key:
        background_tasks.add_task(index_purchase_documents, purchase_documents)
    else:
        logger.warning("GEMINI_API_KEY is unset; purchase indexing is deferred to the reindex script.")
    return order


@router.get("/orders")
def orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_user_orders(db, user.id)


@router.get("/orders/{order_id}")
def order_detail(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = get_order_details(db, user.id, order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.get("/payments")
def payments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_payment_history(db, user.id)


@router.get("/conversations")
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).all()


@router.post("/conversations")
def create_conversation(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = Conversation(user_id=user.id)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    return conversation


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    db.delete(conversation)
    db.commit()
    return {"ok": True}


@router.post("/chat/{conversation_id}")
def chat(conversation_id: int, payload: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    message = str(payload.get("message", "")).strip()
    if not message:
        raise HTTPException(400, "Message is required")
    db.add(Message(conversation_id=conversation.id, role="user", content=message))
    answer = generate_grounded_answer(db, user.id, conversation.id, message)
    db.add(Message(conversation_id=conversation.id, role="assistant", content=answer))
    conversation.updated_at = func.now()
    db.commit()
    return {"answer": answer}


def index_purchase_documents(documents: list[tuple[int, str, dict]]):
    if not documents:
        return
    from app.services.vector_store import VectorStore

    store = VectorStore()
    store.upsert_purchase_documents(documents)


def _is_unique_violation(error: IntegrityError) -> bool:
    original = error.orig
    sqlstate = getattr(original, "sqlstate", None) or getattr(original, "pgcode", None)
    if sqlstate:
        return sqlstate == "23505"
    message = str(original).lower()
    return "unique constraint failed: users.email" in message


def generate_grounded_answer(db: Session, user_id: int, conversation_id: int, message: str) -> str:
    from datetime import datetime
    lower = message.lower()
    history = db.query(Message).filter(Message.conversation_id == conversation_id).order_by(Message.created_at.desc()).limit(8).all()
    context = "\n".join(f"{m.role}: {m.content}" for m in reversed(history))

    if any(word in lower for word in ("spent", "how much money")):
        year = datetime.utcnow().year if "this year" in lower else None
        total = calculate_total_spending(db, user_id, year)
        return f"You have spent ₹{total:.2f}" + (f" in {year}" if year else "") + "."
    if "failed" in lower and "payment" in lower:
        payments = [p for p in get_payment_history(db, user_id) if p.status == "failed"]
        if not payments:
            return "You have no failed payments."
        return "Your failed payments: " + "; ".join(f"₹{p.amount:.2f} for order #{p.order_id} on {p.created_at:%Y-%m-%d}" for p in payments[:5]) + "."
    if "latest" in lower and "order" in lower:
        order = get_user_orders(db, user_id, 1)
        if not order:
            return "You have no orders yet."
        o = order[0]
        return f"Your latest order is #{o.id}, status: {o.status}, total: ₹{o.total_amount:.2f}, placed on {o.created_at:%Y-%m-%d}."
    if "paid" in lower or "how much" in lower:
        order = get_user_orders(db, user_id, 1)
        if not order:
            return "You have no previous orders."
        o = order[0]
        return f"You paid ₹{o.total_amount:.2f} for order #{o.id}."
    if "previous" in lower or "purchased" in lower or "bought" in lower or "shoes" in lower:
        items = search_historical_semantic(db, user_id, message)
        if not items:
            return "I could not find matching purchases in your order history."
        return "Your purchases include: " + "; ".join(f"{i.product_name} (₹{i.purchase_price:.2f}, quantity {i.quantity})" for i in items[:8]) + "."
    if "return policy" in lower or "policy" in lower:
        return "Standard returns are accepted within 30 days of delivery for unused items in original packaging."
    if "previous conversation" in lower or "discuss" in lower:
        prior = db.query(Conversation).filter(Conversation.user_id == user_id, Conversation.id != conversation_id).order_by(Conversation.updated_at.desc()).first()
        if not prior or not prior.messages:
            return "I do not have an earlier conversation in your history."
        recent = prior.messages[-3:]
        return "Earlier, you discussed: " + " | ".join(f"{m.role}: {m.content}" for m in recent)
    recommendations = recommend_products(db, " ".join(word for word in lower.split() if len(word) > 3), 6)
    if recommendations:
        return "Here are available products you may like: " + "; ".join(f"{p.name} (₹{p.price:.2f})" for p in recommendations[:6]) + "."
    return "I could not find enough information for that request. Try asking about your orders, payments, purchases, or return policy."

import logging
from decimal import Decimal
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy import func, or_
from app.auth import get_current_user, hash_password, verify_password, create_token
from app.config import settings
from app.database import get_db
from app.models import User, Category, Product, Cart, CartItem, Order, OrderItem, Payment, Conversation, Message
from app.schemas import *
from app.services.chat import (
    generate_grounded_answer,
    get_payment_history,
)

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
    result = [{"id": c.id, "name": c.name} for c in db.query(Category).all()]
    logger.info("Category API returned %d rows.", len(result))
    return result


@router.get("/products", response_model=list[ProductOut])
def products(category: str | None = None, search: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Product).options(joinedload(Product.category))
    if category:
        query = query.join(Category).filter(func.lower(Category.name) == category.lower())
    if search and search.strip():
        search_term = search.strip().lower()
        query = query.filter(
            or_(
                func.lower(Product.name).contains(search_term),
                func.lower(Product.description).contains(search_term),
                func.lower(func.coalesce(Product.brand, "")).contains(search_term),
            )
        )
    result = query.all()
    logger.info(
        "Product API returned %d rows (category_filter=%s, search_filter=%s).",
        len(result),
        bool(category),
        bool(search and search.strip()),
    )
    return result


@router.get("/products/{product_id}", response_model=ProductOut)
def product_detail(product_id: int, db: Session = Depends(get_db)):
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )
    if not product:
        raise HTTPException(404, "Product not found")
    return product


@router.get("/cart", response_model=list[CartItemOut])
def get_cart(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if not cart:
        return []
    return (
        db.query(CartItem)
        .options(joinedload(CartItem.product).joinedload(Product.category))
        .filter(CartItem.cart_id == cart.id)
        .all()
    )


@router.post("/cart")
def add_cart(data: CartItemRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = db.query(Cart).filter(Cart.user_id == user.id).with_for_update().first()
    if not cart:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()

    product = db.query(Product).filter(Product.id == data.product_id).with_for_update().first()
    if not product:
        raise HTTPException(404, "Product not found")
    if product.is_discontinued or product.stock < 1:
        raise HTTPException(409, "Product is not available")

    item = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.product_id == data.product_id,
            CartItem.variant == data.variant,
        )
        .with_for_update()
        .first()
    )
    if item:
        if item.quantity + data.quantity > product.stock:
            raise HTTPException(409, "Requested quantity exceeds available stock")
        item.quantity += data.quantity
    else:
        if data.quantity > product.stock:
            raise HTTPException(409, "Requested quantity exceeds available stock")
        db.add(CartItem(cart_id=cart.id, product_id=data.product_id, quantity=data.quantity, variant=data.variant))
    db.commit()
    return {"ok": True}


@router.patch("/cart/{item_id}")
def update_cart_item(
    item_id: int,
    data: CartItemUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == user.id)
        .with_for_update()
        .first()
    )
    if not cart:
        raise HTTPException(404, "Cart item not found")
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .with_for_update()
        .first()
    )
    if not item:
        raise HTTPException(404, "Cart item not found")
    product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
    if not product or product.is_discontinued or data.quantity > product.stock:
        raise HTTPException(409, "Requested quantity exceeds available stock")
    item.quantity = data.quantity
    db.commit()
    return {"ok": True}


@router.delete("/cart/{item_id}")
def delete_cart_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cart = (
        db.query(Cart)
        .filter(Cart.user_id == user.id)
        .with_for_update()
        .first()
    )
    if not cart:
        raise HTTPException(404, "Cart item not found")
    item = (
        db.query(CartItem)
        .filter(CartItem.id == item_id, CartItem.cart_id == cart.id)
        .with_for_update()
        .first()
    )
    if not item:
        raise HTTPException(404, "Cart item not found")
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.post("/checkout", response_model=OrderOut)
def checkout(
    data: CheckoutRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=16, max_length=64),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    user_id = user.id
    if db.in_transaction():
        db.commit()
    try:
        with db.begin():
            existing = (
                db.query(Order)
                .options(selectinload(Order.items))
                .filter(Order.user_id == user_id, Order.checkout_key == idempotency_key)
                .first()
            )
            if existing:
                return existing

            cart = (
                db.query(Cart)
                .filter(Cart.user_id == user_id)
                .with_for_update()
                .first()
            )
            if not cart:
                raise HTTPException(400, "Cart is empty")

            existing = (
                db.query(Order)
                .options(selectinload(Order.items))
                .filter(Order.user_id == user_id, Order.checkout_key == idempotency_key)
                .first()
            )
            if existing:
                return existing

            cart_items = (
                db.query(CartItem)
                .filter(CartItem.cart_id == cart.id)
                .with_for_update()
                .all()
            )
            if not cart_items:
                raise HTTPException(400, "Cart is empty")

            product_ids = {item.product_id for item in cart_items}
            products_by_id = {
                product.id: product
                for product in (
                    db.query(Product)
                    .filter(Product.id.in_(product_ids))
                    .order_by(Product.id)
                    .with_for_update()
                    .all()
                )
            }
            if set(products_by_id) != product_ids:
                raise HTTPException(409, "A cart product is no longer available")

            total = Decimal("0.00")
            for item in cart_items:
                product = products_by_id[item.product_id]
                if product.is_discontinued or item.quantity > product.stock:
                    raise HTTPException(
                        409,
                        f"Insufficient stock for {product.name}",
                    )
                total += product.price * item.quantity
                product.stock -= item.quantity

            order = Order(
                user_id=user_id,
                status="processing",
                total_amount=total,
                shipping_address=data.shipping_address,
                checkout_key=idempotency_key,
            )
            db.add(order)
            db.flush()

            for item in cart_items:
                product = products_by_id[item.product_id]
                db.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_name=product.name,
                        product_description=product.description,
                        product_image=product.image_url,
                        quantity=item.quantity,
                        purchase_price=product.price,
                        variant=item.variant,
                    )
                )
            db.add(
                Payment(
                    order_id=order.id,
                    user_id=user_id,
                    amount=total,
                    status="successful",
                    method="simulated",
                )
            )
            for item in cart_items:
                db.delete(item)
            db.flush()
    except IntegrityError as exc:
        db.rollback()
        existing = (
            db.query(Order)
            .options(selectinload(Order.items))
            .filter(Order.user_id == user_id, Order.checkout_key == idempotency_key)
            .first()
        )
        if existing:
            return existing
        raise HTTPException(409, "Checkout conflicts with an existing order") from exc

    order = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user_id, Order.checkout_key == idempotency_key)
        .one()
    )
    purchase_documents = []
    product_ids = {
        item.product_id for item in order.items if item.product_id is not None
    }
    product_brands: dict[int, str | None] = {}
    if product_ids:
        product_brands = {
            product.id: product.brand
            for product in db.query(Product).filter(Product.id.in_(product_ids)).all()
        }
    for item in order.items:
        brand = product_brands.get(item.product_id)
        text = (
            f"{item.product_name} by {brand or 'an unknown brand'}: "
            f"{item.product_description}. Purchased for "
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
                "brand": brand,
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


@router.get("/orders", response_model=list[OrderOut])
def orders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )


@router.get("/orders/{order_id}", response_model=OrderOut)
def order_detail(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    order = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.get("/payments", response_model=list[PaymentOut])
def payments(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return get_payment_history(db, user.id)


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).all()


@router.post("/conversations", response_model=ConversationOut)
def create_conversation(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = Conversation(user_id=user.id)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def conversation_detail(conversation_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = (
        db.query(Conversation)
        .options(selectinload(Conversation.messages))
        .filter(Conversation.id == conversation_id, Conversation.user_id == user.id)
        .first()
    )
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


@router.post("/chat/{conversation_id}", response_model=ChatResponse)
def chat(conversation_id: int, payload: ChatRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.user_id == user.id).first()
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    message = payload.message.strip()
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

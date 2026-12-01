from sqlalchemy.orm import Session
from app.database import engine
from app.models import Order, OrderItem, Product
from app.config import settings
from app.services.vector_store import VectorStore


def purchase_documents(db: Session):
    rows = (
        db.query(OrderItem, Order.user_id, Order.id)
        .join(Order, Order.id == OrderItem.order_id)
        .order_by(OrderItem.id)
        .yield_per(100)
    )
    for item, user_id, order_id in rows:
        yield (
            item.id,
            f"{item.product_name}: {item.product_description}. Purchased for "
            f"{item.purchase_price} on {item.purchase_date}. Quantity {item.quantity}. "
            f"Variant {item.variant or 'standard'}.",
            {
                "user_id": user_id,
                "order_id": order_id,
                "order_item_id": item.id,
                "product_id": item.product_id,
                "document_type": "purchase",
                "purchase_date": str(item.purchase_date),
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
            },
        )


def public_documents(db: Session):
    products = db.query(Product).order_by(Product.id).yield_per(100)
    for product in products:
        yield (
            product.id,
            f"{product.name}: {product.description}. Category ID {product.category_id}.",
            {
                "product_id": product.id,
                "document_type": "product",
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
            },
        )
    policies = [
        ("return-policy", "Returns: unused items are accepted within 30 days of delivery in original packaging."),
        ("shipping-policy", "Standard shipping takes 3 to 7 business days. Processing orders ship first."),
        ("payment-policy", "Payments may be successful, pending or failed. Failed payments are not charged."),
    ]
    for index, (name, text) in enumerate(policies, start=100000):
        yield (
            index,
            text,
            {
                "document_type": "policy",
                "name": name,
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
            },
        )


def run():
    store = VectorStore()
    store.ensure_collections()
    with Session(engine) as db:
        purchase_count = store.upsert_purchase_documents(purchase_documents(db))
        public_count = store.upsert_public_documents(public_documents(db))
    print(f"Indexed {purchase_count} purchases and {public_count} public documents.")
    print(f"Active Qdrant collections: {store.private_collection}, {store.public_collection}")
    print("Previous embedding-version collections were left untouched.")


if __name__ == "__main__":
    run()

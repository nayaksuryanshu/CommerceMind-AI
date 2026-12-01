from sqlalchemy.orm import Session
from app.database import engine
from app.models import Order, OrderItem, Product
from app.config import settings
from app.services.policies import POLICY_DOCUMENTS
from app.services.vector_store import VectorStore


def purchase_documents(db: Session):
    rows = (
        db.query(OrderItem, Order.user_id, Order.id, Product.brand)
        .join(Order, Order.id == OrderItem.order_id)
        .outerjoin(Product, Product.id == OrderItem.product_id)
        .order_by(OrderItem.id)
        .yield_per(100)
    )
    for item, user_id, order_id, brand in rows:
        yield (
            item.id,
            f"{item.product_name} by {brand or 'an unknown brand'}: "
            f"{item.product_description}. Purchased for "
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
            f"{product.name} by {product.brand or 'an unknown brand'}: "
            f"{product.description}. Category ID {product.category_id}.",
            {
                "product_id": product.id,
                "brand": product.brand,
                "category_id": product.category_id,
                "document_type": "product",
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
            },
        )
    for index, (name, text) in enumerate(POLICY_DOCUMENTS, start=100000):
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

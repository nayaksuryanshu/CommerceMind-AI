from sqlalchemy.orm import Session
from app.database import engine
from app.models import Order, Product
from app.services.vector_store import VectorStore


def run():
    store = VectorStore()
    store.ensure_collections()
    with Session(engine) as db:
        for order in db.query(Order).all():
            for item in order.items:
                text = f"{item.product_name}: {item.product_description}. Purchased for {item.purchase_price} on {item.purchase_date}. Quantity {item.quantity}. Variant {item.variant or 'standard'}."
                store.upsert_purchase(item.id, text, {
                    "user_id": order.user_id, "order_id": order.id, "product_id": item.product_id,
                    "document_type": "purchase", "purchase_date": str(item.purchase_date),
                })
        for product in db.query(Product).all():
            store.upsert_public(product.id, f"{product.name}: {product.description}. Category ID {product.category_id}.", {
                "product_id": product.id, "document_type": "product",
            })
        policies = [
            ("return-policy", "Returns: unused items are accepted within 30 days of delivery in original packaging."),
            ("shipping-policy", "Standard shipping takes 3 to 7 business days. Processing orders ship first."),
            ("payment-policy", "Payments may be successful, pending or failed. Failed payments are not charged."),
        ]
        for index, (name, text) in enumerate(policies, start=100000):
            store.upsert_public(index, text, {"document_type": "policy", "name": name})
    print("Reindexed purchases and public catalog.")


if __name__ == "__main__":
    run()

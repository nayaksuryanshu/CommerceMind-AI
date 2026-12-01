import random
from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy.orm import Session
from app.database import engine, Base
from app.models import *
from app.auth import hash_password

Base.metadata.create_all(engine)
random.seed(42)


def run():
    with Session(engine) as db:
        db.query(Message).delete()
        db.query(Conversation).delete()
        db.query(Payment).delete()
        db.query(OrderItem).delete()
        db.query(Order).delete()
        db.query(CartItem).delete()
        db.query(Cart).delete()
        db.query(Product).delete()
        db.query(Category).delete()
        db.query(User).delete()
        db.commit()

        category_names = ["Shoes", "Electronics", "Fashion", "Home", "Sports", "Accessories"]
        categories = [Category(name=name) for name in category_names]
        db.add_all(categories)
        db.flush()
        names = [
            "Runner Pro", "Urban Sneakers", "Trail Boots", "Wireless Headphones", "Smart Watch",
            "Phone Stand", "Laptop Sleeve", "Cotton T-Shirt", "Denim Jacket", "Linen Shirt",
            "Coffee Maker", "Table Lamp", "Yoga Mat", "Fitness Bottle", "Backpack",
        ]
        products = []
        for i in range(50):
            category = categories[i % len(categories)]
            name = names[i % len(names)] + (f" {i // len(names) + 1}" if i >= len(names) else "")
            products.append(Product(
                category_id=category.id,
                name=name,
                description=f"Premium {category.name.lower()} item designed for comfort, durability and everyday use.",
                price=round(random.uniform(499, 8999), 2),
                image_url=f"https://images.unsplash.com/photo-{1500000000 + i * 7919}?auto=format&fit=crop&w=600&q=80",
                stock=random.randint(0, 80),
                is_discontinued=i in (7, 19, 31),
            ))
        db.add_all(products)
        db.flush()

        users = []
        for i in range(5):
            user = User(name=f"Customer {i + 1}", email=f"customer{i + 1}@example.com",
                        password_hash=hash_password("password123"),
                        phone=f"987654321{i}", address=f"{i + 10} Market Road, Mumbai")
            db.add(user)
            db.flush()
            db.add(Cart(user_id=user.id))
            users.append(user)
        db.flush()

        statuses = ["delivered", "processing", "cancelled"]
        payment_statuses = ["successful", "successful", "successful", "pending", "failed"]
        for user in users:
            for order_number in range(20):
                purchase_date = datetime.utcnow() - timedelta(days=random.randint(1, 365))
                status = random.choice(statuses)
                order = Order(user_id=user.id, status=status, total_amount=0,
                              created_at=purchase_date, shipping_address=user.address)
                db.add(order)
                db.flush()
                total = 0
                for item_number in range(random.randint(1, 3)):
                    product = random.choice(products)
                    quantity = random.randint(1, 2)
                    price = product.price
                    if random.random() < 0.25:
                        price = price * 0.85
                    total += price * quantity
                    db.add(OrderItem(order_id=order.id, product_id=product.id,
                                     product_name=product.name, product_description=product.description,
                                     product_image=product.image_url, quantity=quantity,
                                     purchase_price=price, variant=random.choice([None, "Black", "Medium", "Size 42"]),
                                     purchase_date=purchase_date))
                order.total_amount = round(total, 2)
                payment_status = random.choice(payment_statuses)
                db.add(Payment(order_id=order.id, user_id=user.id, amount=order.total_amount,
                               status=payment_status, method="simulated", created_at=purchase_date))
            conversation = Conversation(user_id=user.id, title="Shopping assistant")
            db.add(conversation)
            db.flush()
            db.add_all([
                Message(conversation_id=conversation.id, role="user", content="What did I buy recently?"),
                Message(conversation_id=conversation.id, role="assistant", content="I can retrieve your recent purchases."),
            ])
        db.commit()
        print("Seeded 5 users, 50 products and 100 orders.")


if __name__ == "__main__":
    run()

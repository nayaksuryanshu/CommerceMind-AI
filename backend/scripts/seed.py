from decimal import Decimal

from sqlalchemy.orm import Session

from app.database import engine
from app.models import Category, Product


CATEGORY_NAMES = ("Shoes", "Electronics", "Fashion", "Home", "Sports", "Accessories")
DEMO_PRODUCTS = (
    ("Runner Pro", "Shoes", "Lightweight running shoes for everyday training.", "2499.00", 24),
    ("Urban Sneakers", "Shoes", "Versatile sneakers with cushioned soles.", "1899.00", 18),
    ("Trail Boots", "Shoes", "Durable boots designed for outdoor trails.", "3299.00", 12),
    ("Wireless Headphones", "Electronics", "Wireless over-ear headphones with clear sound.", "3999.00", 20),
    ("Smart Watch", "Electronics", "Fitness tracking and notifications on your wrist.", "5499.00", 14),
    ("Phone Stand", "Electronics", "Adjustable desk stand for smartphones.", "499.00", 30),
    ("Cotton T-Shirt", "Fashion", "Soft cotton everyday t-shirt.", "799.00", 25),
    ("Denim Jacket", "Fashion", "Classic denim jacket with a comfortable fit.", "2799.00", 10),
    ("Linen Shirt", "Fashion", "Breathable linen shirt for warm weather.", "1599.00", 16),
    ("Coffee Maker", "Home", "Compact coffee maker for home brewing.", "2199.00", 9),
    ("Table Lamp", "Home", "Minimal table lamp for a reading corner.", "1299.00", 13),
    ("Yoga Mat", "Sports", "Non-slip mat for yoga and floor exercises.", "999.00", 22),
    ("Fitness Bottle", "Sports", "Reusable bottle for workouts and daily use.", "399.00", 35),
    ("Backpack", "Accessories", "Everyday backpack with multiple storage pockets.", "1799.00", 17),
    ("Laptop Sleeve", "Accessories", "Padded sleeve for carrying a laptop.", "899.00", 19),
)


def run():
    with Session(engine) as db:
        categories = {category.name: category for category in db.query(Category).all()}
        created_categories = 0
        for name in CATEGORY_NAMES:
            if name not in categories:
                category = Category(name=name)
                db.add(category)
                categories[name] = category
                created_categories += 1
        db.flush()

        existing_names = {
            name for (name,) in db.query(Product.name).all()
        }
        created_products = 0
        for name, category_name, description, price, stock in DEMO_PRODUCTS:
            if name in existing_names:
                continue
            db.add(
                Product(
                    category_id=categories[category_name].id,
                    name=name,
                    description=description,
                    price=Decimal(price),
                    image_url="https://images.unsplash.com/photo-1490481651871-ab68de25d43d",
                    stock=stock,
                    is_discontinued=False,
                )
            )
            existing_names.add(name)
            created_products += 1

        db.commit()

    print(
        f"Seed complete: added {created_categories} categories and "
        f"{created_products} products; existing records were preserved."
    )


if __name__ == "__main__":
    run()

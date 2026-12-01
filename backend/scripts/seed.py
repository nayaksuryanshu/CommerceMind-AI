import argparse
import calendar
import logging
import os
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.auth import hash_password
from app.database import engine
from app.models import Cart, Category, Order, OrderItem, Payment, Product, User
from scripts.catalog_data import CATEGORY_IMAGES, PRODUCTS_BY_CATEGORY


logger = logging.getLogger(__name__)
CATEGORY_NAMES = tuple(PRODUCTS_BY_CATEGORY)
DEMO_CUSTOMERS = (
    ("Aanya Mehta", "customer1@example.com"),
    ("Rohan Iyer", "customer2@example.com"),
    ("Mira Kapoor", "customer3@example.com"),
    ("Kabir Shah", "customer4@example.com"),
    ("Nisha Rao", "customer5@example.com"),
)
ORDER_PAYMENT_STATUSES = (
    ("delivered", "successful"),
    ("delivered", "successful"),
    ("shipped", "successful"),
    ("processing", "pending"),
    ("cancelled", "refunded"),
    ("cancelled", "failed"),
)
SHIPPING_CITIES = (
    "Pune",
    "Bengaluru",
    "Jaipur",
    "Hyderabad",
    "Kochi",
    "Ahmedabad",
)


def _catalog_rows():
    for category_name, products in PRODUCTS_BY_CATEGORY.items():
        for name, brand, description, price, stock in products:
            yield {
                "name": name,
                "category_name": category_name,
                "brand": brand,
                "description": description,
                "price": Decimal(price),
                "stock": stock,
                "image_url": CATEGORY_IMAGES[category_name],
            }


def _date_months_ago(date: datetime, months: int) -> datetime:
    month_index = date.year * 12 + date.month - 1 - months
    year, month_zero_based = divmod(month_index, 12)
    month = month_zero_based + 1
    day = min(date.day, calendar.monthrange(year, month)[1])
    return date.replace(
        year=year,
        month=month,
        day=day,
        hour=12,
        minute=0,
        second=0,
        microsecond=0,
    )


def _validate_demo_password(password: str | None) -> str:
    if not password or len(password.encode("utf-8")) < 16:
        raise ValueError(
            "Set DEMO_CUSTOMER_PASSWORD to a private password of at least 16 characters "
            "before using --include-demo-data."
        )
    if len(password.encode("utf-8")) > 72:
        raise ValueError("DEMO_CUSTOMER_PASSWORD must be at most 72 UTF-8 bytes.")
    return password


def _seed_catalog(db: Session, categories: dict[str, Category]) -> tuple[int, int]:
    created_categories = 0
    for name in CATEGORY_NAMES:
        if name not in categories:
            category = Category(name=name)
            db.add(category)
            categories[name] = category
            created_categories += 1
    db.flush()

    catalog_rows = list(_catalog_rows())
    catalog_names = [product["name"] for product in catalog_rows]
    existing_names = {
        name
        for (name,) in db.query(Product.name)
        .filter(Product.name.in_(catalog_names))
        .all()
    }
    created_products = 0
    for product in catalog_rows:
        if product["name"] in existing_names:
            continue
        db.add(
            Product(
                category_id=categories[product["category_name"]].id,
                name=product["name"],
                brand=product["brand"],
                description=product["description"],
                price=product["price"],
                image_url=product["image_url"],
                stock=product["stock"],
                is_discontinued=False,
            )
        )
        existing_names.add(product["name"])
        created_products += 1

    return created_categories, created_products


def _seed_demo_customers(
    db: Session,
    password: str,
    products: list[Product],
) -> tuple[int, int]:
    existing_users = {
        user.email: user
        for user in db.query(User)
        .filter(User.email.in_([email for _, email in DEMO_CUSTOMERS]))
        .all()
    }
    created_users = 0
    for name, email in DEMO_CUSTOMERS:
        if email not in existing_users:
            user = User(
                name=name,
                email=email,
                password_hash=hash_password(password),
            )
            db.add(user)
            existing_users[email] = user
            created_users += 1
    db.flush()

    demo_user_ids = [existing_users[email].id for _, email in DEMO_CUSTOMERS]
    existing_carts = {
        user_id
        for (user_id,) in db.query(Cart.user_id)
        .filter(Cart.user_id.in_(demo_user_ids))
        .all()
    }
    for _, email in DEMO_CUSTOMERS:
        user = existing_users[email]
        if user.id not in existing_carts:
            db.add(Cart(user_id=user.id))
            existing_carts.add(user.id)
    db.flush()

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    existing_order_keys = {
        checkout_key
        for (checkout_key,) in db.query(Order.checkout_key)
        .filter(
            Order.user_id.in_(demo_user_ids),
            Order.checkout_key.like("demo-history-%"),
        )
        .all()
    }
    created_orders = 0
    for customer_index, (_, email) in enumerate(DEMO_CUSTOMERS):
        user = existing_users[email]
        for month_offset in range(1, 13):
            order_date = _date_months_ago(now, month_offset)
            checkout_key = (
                f"demo-history-{customer_index + 1}-{order_date.strftime('%Y%m')}"
            )
            if checkout_key in existing_order_keys:
                continue

            first_index = (customer_index * 13 + month_offset * 7) % len(products)
            second_index = (first_index + 17 + month_offset) % len(products)
            selected = (products[first_index], products[second_index])
            quantities = (1 + (customer_index + month_offset) % 2, 1)
            total = sum(
                (product.price * quantity for product, quantity in zip(selected, quantities)),
                Decimal("0.00"),
            )
            order_status, payment_status = ORDER_PAYMENT_STATUSES[
                (customer_index + month_offset) % len(ORDER_PAYMENT_STATUSES)
            ]
            order = Order(
                user_id=user.id,
                status=order_status,
                total_amount=total,
                created_at=order_date,
                shipping_address=(
                    f"{20 + customer_index} Example Road, "
                    f"{SHIPPING_CITIES[(customer_index + month_offset) % len(SHIPPING_CITIES)]}"
                ),
                checkout_key=checkout_key,
            )
            db.add(order)
            db.flush()

            for product, quantity in zip(selected, quantities):
                db.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        product_name=product.name,
                        product_description=product.description,
                        product_image=product.image_url,
                        quantity=quantity,
                        purchase_price=product.price,
                        purchase_date=order_date,
                    )
                )
            db.add(
                Payment(
                    order_id=order.id,
                    user_id=user.id,
                    amount=total,
                    status=payment_status,
                    method="simulated",
                    created_at=order_date,
                )
            )
            created_orders += 1

    return created_users, created_orders


def run(include_demo_data: bool = False, demo_password: str | None = None):
    if include_demo_data:
        demo_password = _validate_demo_password(
            demo_password or os.environ.get("DEMO_CUSTOMER_PASSWORD")
        )

    catalog_names = [product["name"] for product in _catalog_rows()]
    existing_category_names = set(CATEGORY_NAMES)
    with Session(engine) as db:
        existing_product_count = db.query(Product).count()
        existing_catalog_product_count = (
            db.query(Product.name)
            .filter(Product.name.in_(catalog_names))
            .count()
        )
        existing_category_count = db.query(Category).count()
        existing_catalog_category_count = (
            db.query(Category.name)
            .filter(Category.name.in_(CATEGORY_NAMES))
            .count()
        )
        categories = {
            category.name: category
            for category in db.query(Category).all()
        }
        created_categories, created_products = _seed_catalog(db, categories)
        created_users = created_orders = 0
        if include_demo_data:
            catalog_names = [product["name"] for product in _catalog_rows()]
            products = (
                db.query(Product)
                .filter(Product.name.in_(catalog_names))
                .order_by(Product.id)
                .all()
            )
            created_users, created_orders = _seed_demo_customers(
                db,
                demo_password,
                products,
            )

        catalog_product_names = {
            name
            for (name,) in db.query(Product.name)
            .filter(Product.name.in_(catalog_names))
            .all()
        }
        missing_product_names = set(catalog_names) - catalog_product_names
        catalog_category_names = {
            name
            for (name,) in db.query(Category.name)
            .filter(Category.name.in_(CATEGORY_NAMES))
            .all()
        }
        missing_category_names = existing_category_names - catalog_category_names
        if missing_product_names or missing_category_names:
            raise RuntimeError(
                "Catalog seed did not persist all expected records: "
                f"{len(missing_product_names)} products and "
                f"{len(missing_category_names)} categories are missing."
            )

        db.commit()
        total_product_count = db.query(Product).count()
        total_category_count = db.query(Category).count()
        catalog_product_count = db.query(Product.name).filter(
            Product.name.in_(catalog_names)
        ).count()

    logger.info(
        "Catalog seed committed (database_backend=%s): inserted_products=%d "
        "existing_products=%d existing_catalog_products=%d total_products=%d "
        "catalog_products=%d inserted_categories=%d existing_categories=%d "
        "existing_catalog_categories=%d total_categories=%d",
        engine.dialect.name,
        created_products,
        existing_product_count,
        existing_catalog_product_count,
        total_product_count,
        catalog_product_count,
        created_categories,
        existing_category_count,
        existing_catalog_category_count,
        total_category_count,
    )
    if include_demo_data:
        logger.info(
            "Demo seed added %d accounts and %d orders with simulated payments.",
            created_users,
            created_orders,
        )
        logger.info("The demo password is never printed or logged.")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Seed catalog and optional demo commerce data.")
    parser.add_argument(
        "--include-demo-data",
        action="store_true",
        help="Create demo customers and 12 months of simulated order/payment history.",
    )
    args = parser.parse_args()
    run(include_demo_data=args.include_demo_data)


if __name__ == "__main__":
    main()

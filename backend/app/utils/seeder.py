"""
QueryMind AI - Sample Data Seeder

Generates realistic synthetic e-commerce demo data.
ALL DATA IS SYNTHETIC — not real customer information.
Used for development and demonstration purposes only.
"""
import logging
import random
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.orm_models import Customer, Product, Order, OrderItem, OrderStatus

logger = logging.getLogger(__name__)

# ── Seed data constants ──────────────────────────────────────────────────────

REGIONS = ["North", "South", "East", "West", "Central"]

CITIES_BY_REGION = {
    "North": ["Chicago", "Minneapolis", "Detroit", "Milwaukee", "Indianapolis"],
    "South": ["Houston", "Dallas", "Atlanta", "Miami", "Nashville"],
    "East": ["New York", "Boston", "Philadelphia", "Washington DC", "Charlotte"],
    "West": ["Los Angeles", "San Francisco", "Seattle", "Phoenix", "Denver"],
    "Central": ["Kansas City", "Omaha", "Oklahoma City", "Tulsa", "Wichita"],
}

FIRST_NAMES = [
    "Emma", "Liam", "Olivia", "Noah", "Ava", "Elijah", "Sophia", "Lucas",
    "Isabella", "Mason", "Mia", "Ethan", "Charlotte", "Oliver", "Amelia",
    "Aiden", "Harper", "James", "Evelyn", "Logan", "Abigail", "Benjamin",
    "Emily", "Jackson", "Ella", "Sebastian", "Madison", "Carter", "Scarlett",
    "Jayden", "Victoria", "Luke", "Luna", "Daniel", "Grace", "Henry", "Chloe",
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
    "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Lee", "Perez", "Thompson", "White", "Harris", "Sanchez", "Clark",
    "Ramirez", "Lewis", "Robinson", "Walker", "Young", "Allen", "King",
]

PRODUCTS = [
    # Electronics
    ("Wireless Headphones Pro", "Electronics", 149.99, 200),
    ("Smart Watch Series X", "Electronics", 299.99, 150),
    ("Bluetooth Speaker Mini", "Electronics", 79.99, 300),
    ("USB-C Hub 7-in-1", "Electronics", 49.99, 400),
    ("Laptop Stand Adjustable", "Electronics", 39.99, 350),
    ("Mechanical Keyboard RGB", "Electronics", 129.99, 180),
    ("Gaming Mouse Wireless", "Electronics", 89.99, 220),
    ("Webcam 4K Ultra", "Electronics", 119.99, 160),
    # Home & Kitchen
    ("Coffee Maker Deluxe", "Home & Kitchen", 89.99, 250),
    ("Air Purifier HEPA", "Home & Kitchen", 199.99, 120),
    ("Instant Pot 6-Quart", "Home & Kitchen", 79.99, 200),
    ("Blender Pro 1200W", "Home & Kitchen", 69.99, 180),
    ("Non-Stick Pan Set", "Home & Kitchen", 59.99, 300),
    ("Electric Kettle 1.7L", "Home & Kitchen", 34.99, 400),
    # Clothing & Apparel
    ("Running Shoes Ultra", "Clothing", 119.99, 500),
    ("Yoga Mat Premium", "Clothing", 44.99, 350),
    ("Winter Jacket Warm", "Clothing", 149.99, 200),
    ("Sports T-Shirt Pack", "Clothing", 29.99, 600),
    # Books
    ("Python Machine Learning", "Books", 49.99, 300),
    ("Data Science Handbook", "Books", 44.99, 250),
    ("Business Analytics Guide", "Books", 39.99, 200),
    # Health & Beauty
    ("Vitamin D3 Supplement", "Health & Beauty", 24.99, 500),
    ("Face Moisturizer SPF50", "Health & Beauty", 34.99, 400),
    ("Electric Toothbrush Pro", "Health & Beauty", 79.99, 300),
    # Sports & Outdoors
    ("Resistance Bands Set", "Sports & Outdoors", 24.99, 600),
    ("Camping Backpack 50L", "Sports & Outdoors", 89.99, 150),
    ("Dumbbell Set Adjustable", "Sports & Outdoors", 199.99, 100),
]

ORDER_STATUSES = [
    OrderStatus.delivered.value,
    OrderStatus.delivered.value,  # Weight delivered more
    OrderStatus.delivered.value,
    OrderStatus.shipped.value,
    OrderStatus.processing.value,
    OrderStatus.pending.value,
    OrderStatus.cancelled.value,
]


def _random_date(start_days_ago: int = 365, end_days_ago: int = 0) -> datetime:
    """Return a random datetime within the past N days."""
    days = random.randint(end_days_ago, start_days_ago)
    offset = timedelta(
        days=days,
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )
    return datetime.utcnow() - offset


def seed_if_empty():
    """Seed sample data only if the database has no customers yet."""
    db: Session = SessionLocal()
    try:
        count = db.execute(text("SELECT COUNT(*) FROM customers")).scalar()
        if count and count > 0:
            logger.info("Database already has %d customers — skipping seed.", count)
            return
        logger.info("Seeding synthetic demo data (NOT real customer data)...")
        _seed(db)
        logger.info("Seeding complete.")
    finally:
        db.close()


def _seed(db: Session):
    random.seed(42)  # Reproducible data

    # ── Customers ────────────────────────────────────────────────────────────
    customers = []
    used_emails: set[str] = set()
    for i in range(200):
        region = random.choice(REGIONS)
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        name = f"{first} {last}"
        # Ensure unique email
        base_email = f"{first.lower()}.{last.lower()}"
        email = f"{base_email}@example-demo.com"
        counter = 1
        while email in used_emails:
            email = f"{base_email}{counter}@example-demo.com"
            counter += 1
        used_emails.add(email)

        customer = Customer(
            name=name,
            email=email,
            city=random.choice(CITIES_BY_REGION[region]),
            region=region,
            created_at=_random_date(730, 365),
        )
        customers.append(customer)

    db.add_all(customers)
    db.flush()

    # ── Products ──────────────────────────────────────────────────────────────
    products = []
    for name, category, price, stock in PRODUCTS:
        product = Product(
            product_name=name,
            category=category,
            price=price,
            stock=stock,
        )
        products.append(product)

    db.add_all(products)
    db.flush()

    # ── Orders + Order Items ───────────────────────────────────────────────────
    orders = []
    order_items = []
    for _ in range(800):
        customer = random.choice(customers)
        order_date = _random_date(365, 0)
        status = random.choice(ORDER_STATUSES)

        # Choose 1-4 random products for this order
        num_items = random.randint(1, 4)
        selected_products = random.sample(products, min(num_items, len(products)))

        total_amount = 0.0
        items_for_order = []
        for product in selected_products:
            quantity = random.randint(1, 5)
            # Add slight price variation (discount / markup)
            unit_price = round(product.price * random.uniform(0.85, 1.05), 2)
            total_amount += unit_price * quantity
            items_for_order.append((product, quantity, unit_price))

        order = Order(
            customer_id=customer.customer_id,
            order_date=order_date,
            status=status,
            total_amount=round(total_amount, 2),
        )
        db.add(order)
        db.flush()

        for product, quantity, unit_price in items_for_order:
            item = OrderItem(
                order_id=order.order_id,
                product_id=product.product_id,
                quantity=quantity,
                unit_price=unit_price,
            )
            order_items.append(item)

        orders.append(order)

    db.add_all(order_items)
    db.commit()

    logger.info(
        "Seeded: %d customers, %d products, %d orders, %d order items",
        len(customers), len(products), len(orders), len(order_items),
    )

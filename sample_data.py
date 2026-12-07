"""Generate a SYNTHETIC retail database for the assistant to query.

All data is randomly generated (fixed seed) so results are reproducible.
Nothing here is real business data. You can point the assistant at your own
SQLite database with ``--db`` instead.

Usage:
    python -m text2sql.sample_data --out data/retail.db
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE regions (
    region_id   INTEGER PRIMARY KEY,
    region_name TEXT NOT NULL
);
CREATE TABLE stores (
    store_id   INTEGER PRIMARY KEY,
    store_name TEXT NOT NULL,
    region_id  INTEGER NOT NULL REFERENCES regions(region_id)
);
CREATE TABLE customers (
    customer_id   INTEGER PRIMARY KEY,
    customer_name TEXT NOT NULL,
    segment       TEXT NOT NULL CHECK (segment IN ('Regular', 'VIP'))
);
CREATE TABLE products (
    product_id   INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category     TEXT NOT NULL,
    unit_price   REAL NOT NULL
);
CREATE TABLE sales (
    sale_id      INTEGER PRIMARY KEY,
    sale_date    TEXT NOT NULL,           -- YYYY-MM-DD
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    store_id     INTEGER NOT NULL REFERENCES stores(store_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    unit_price   REAL NOT NULL,
    total_amount REAL NOT NULL
);
CREATE INDEX idx_sales_date    ON sales(sale_date);
CREATE INDEX idx_sales_store   ON sales(store_id);
CREATE INDEX idx_sales_product ON sales(product_id);
CREATE INDEX idx_sales_customer ON sales(customer_id);
"""

REGIONS = ["North", "South", "East", "West", "Central"]
CATEGORIES = {  # category -> (min price, max price)
    "Apparel": (15, 80),
    "Footwear": (30, 120),
    "Accessories": (8, 45),
    "Home": (12, 150),
    "Beauty": (6, 60),
}
START = date(2024, 1, 1)
END = date(2025, 12, 31)


def build_database(
    path: str | Path,
    n_sales: int = 50_000,
    n_customers: int = 2_000,
    n_stores: int = 40,
    n_products: int = 25,
    seed: int = 42,
) -> Path:
    rng = random.Random(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)

    conn.executemany(
        "INSERT INTO regions VALUES (?, ?)", list(enumerate(REGIONS, start=1))
    )
    stores = [
        (i, f"Store {i:02d}", rng.randint(1, len(REGIONS))) for i in range(1, n_stores + 1)
    ]
    conn.executemany("INSERT INTO stores VALUES (?, ?, ?)", stores)

    customers = [
        (i, f"Customer {i:04d}", "VIP" if rng.random() < 0.15 else "Regular")
        for i in range(1, n_customers + 1)
    ]
    conn.executemany("INSERT INTO customers VALUES (?, ?, ?)", customers)

    products = []
    categories = list(CATEGORIES)
    for i in range(1, n_products + 1):
        category = categories[(i - 1) % len(categories)]
        low, high = CATEGORIES[category]
        products.append((i, f"{category} Item {i:02d}", category, round(rng.uniform(low, high), 2)))
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)
    price_of = {p[0]: p[3] for p in products}

    span = (END - START).days
    sales = []
    for sale_id in range(1, n_sales + 1):
        product_id = rng.randint(1, n_products)
        quantity = rng.randint(1, 5)
        unit_price = price_of[product_id]
        sales.append(
            (
                sale_id,
                (START + timedelta(days=rng.randint(0, span))).isoformat(),
                rng.randint(1, n_customers),
                rng.randint(1, n_stores),
                product_id,
                quantity,
                unit_price,
                round(quantity * unit_price, 2),
            )
        )
    conn.executemany("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sales)
    conn.commit()
    conn.close()
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a synthetic retail SQLite database.")
    parser.add_argument("--out", default="data/retail.db")
    parser.add_argument("--sales", type=int, default=50_000)
    parser.add_argument("--customers", type=int, default=2_000)
    parser.add_argument("--stores", type=int, default=40)
    parser.add_argument("--products", type=int, default=25)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    out = build_database(args.out, args.sales, args.customers, args.stores, args.products, args.seed)
    print(f"Created {out} with {args.sales:,} synthetic sales.")


if __name__ == "__main__":
    main()

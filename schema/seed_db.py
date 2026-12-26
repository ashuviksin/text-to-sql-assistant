"""Seed a 100% synthetic hyperlocal food-delivery SQLite database for demo/testing."""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "food_delivery_demo.db"

SCHEMA_SQL = """
DROP TABLE IF EXISTS funnel_sessions;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS delivery_partners;
DROP TABLE IF EXISTS vendors;
DROP TABLE IF EXISTS clusters;

CREATE TABLE clusters (
    cluster_id INTEGER PRIMARY KEY,
    cluster_name TEXT NOT NULL,
    city TEXT NOT NULL,
    zone_tier TEXT NOT NULL
);

CREATE TABLE vendors (
    vendor_id INTEGER PRIMARY KEY,
    vendor_name TEXT NOT NULL,
    cluster_id INTEGER NOT NULL,
    cuisine_type TEXT NOT NULL,
    avg_prep_mins REAL NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE delivery_partners (
    partner_id INTEGER PRIMARY KEY,
    cluster_id INTEGER NOT NULL,
    shift_type TEXT NOT NULL,
    active_status TEXT NOT NULL,
    tenure_months INTEGER NOT NULL,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE orders (
    order_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    vendor_id INTEGER NOT NULL,
    partner_id INTEGER,
    cluster_id INTEGER NOT NULL,
    order_date TEXT NOT NULL,
    order_status TEXT NOT NULL,
    order_value_inr REAL NOT NULL,
    discount_inr REAL NOT NULL DEFAULT 0.0,
    prep_time_mins REAL,
    delivery_time_mins REAL,
    sla_breached INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (vendor_id) REFERENCES vendors(vendor_id),
    FOREIGN KEY (partner_id) REFERENCES delivery_partners(partner_id),
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);

CREATE TABLE funnel_sessions (
    session_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    cluster_id INTEGER NOT NULL,
    session_date TEXT NOT NULL,
    viewed_menu INTEGER NOT NULL,
    added_to_cart INTEGER NOT NULL,
    reached_checkout INTEGER NOT NULL,
    completed_order INTEGER NOT NULL,
    FOREIGN KEY (cluster_id) REFERENCES clusters(cluster_id)
);
"""


def seed_database(db_path: Path = DEFAULT_DB_PATH, seed: int = 42) -> Path:
    """Create and populate the synthetic SQLite database."""
    rng = random.Random(seed)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.executescript(SCHEMA_SQL)

    cities = ["Pune", "Bengaluru", "Hyderabad", "Lucknow"]
    tiers = ["High-Density", "Mid-Density", "Emerging"]
    clusters = [
        (i, f"Cluster-{i:02d}", cities[(i - 1) % len(cities)], tiers[(i - 1) % len(tiers)])
        for i in range(1, 51)
    ]
    cur.executemany("INSERT INTO clusters VALUES (?, ?, ?, ?)", clusters)

    cuisines = ["North Indian", "South Indian", "Biryani", "Bowls", "Snacks", "Bakery"]
    vendors = [
        (
            i,
            f"Demo Kitchen {i:03d}",
            rng.randint(1, 50),
            rng.choice(cuisines),
            round(rng.uniform(11.0, 28.0), 1),
            1 if rng.random() > 0.08 else 0,
        )
        for i in range(1, 101)
    ]
    cur.executemany("INSERT INTO vendors VALUES (?, ?, ?, ?, ?, ?)", vendors)

    shifts = ["Lunch", "Dinner", "All-Day"]
    statuses = ["Active", "Active", "Active", "Inactive"]
    partners = [
        (i, rng.randint(1, 50), rng.choice(shifts), rng.choice(statuses), rng.randint(1, 30))
        for i in range(1, 161)
    ]
    cur.executemany("INSERT INTO delivery_partners VALUES (?, ?, ?, ?, ?)", partners)

    start_day = date(2026, 9, 1)
    orders = []
    for order_id in range(1, 1201):
        vendor = rng.choice(vendors)
        vendor_id, _, cluster_id, _, avg_prep, _ = vendor
        order_dt = (start_day + timedelta(days=rng.randint(0, 89))).isoformat()
        roll = rng.random()
        if roll < 0.84:
            status = "Delivered"
            partner_id = rng.randint(1, 160)
            prep = round(max(6.0, rng.gauss(avg_prep, 4.5)), 1)
            delivery = round(max(12.0, prep + rng.uniform(10.0, 28.0)), 1)
            sla_breached = 1 if delivery > 42.0 else 0
        elif roll < 0.94:
            status = "Cancelled"
            partner_id = None
            prep = None
            delivery = None
            sla_breached = 0
        else:
            status = "Delayed"
            partner_id = rng.randint(1, 160)
            prep = round(max(18.0, rng.gauss(avg_prep + 10.0, 5.0)), 1)
            delivery = round(prep + rng.uniform(22.0, 35.0), 1)
            sla_breached = 1

        value = round(rng.uniform(160.0, 780.0), 2)
        discount = round(value * rng.choice([0.0, 0.05, 0.1, 0.15]), 2)
        orders.append(
            (
                order_id,
                rng.randint(1, 600),
                vendor_id,
                partner_id,
                cluster_id,
                order_dt,
                status,
                value,
                discount,
                prep,
                delivery,
                sla_breached,
            )
        )
    cur.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", orders)

    sessions = []
    for session_id in range(1, 2001):
        session_dt = (start_day + timedelta(days=rng.randint(0, 89))).isoformat()
        viewed = 1
        cart = 1 if rng.random() < 0.62 else 0
        checkout = 1 if cart and rng.random() < 0.66 else 0
        completed = 1 if checkout and rng.random() < 0.72 else 0
        sessions.append(
            (session_id, rng.randint(1, 600), rng.randint(1, 50), session_dt, viewed, cart, checkout, completed)
        )
    cur.executemany("INSERT INTO funnel_sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sessions)

    conn.commit()
    conn.close()
    return db_path


if __name__ == "__main__":
    out = seed_database()
    print(f"Seeded synthetic database at: {out}")

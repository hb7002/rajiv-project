"""SQLite database for farmers, logins and sale records.

Every query uses ? placeholders, which prevents SQL injection.
"""
import sqlite3
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS farmers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    village_id TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    farmer_id INTEGER NOT NULL REFERENCES farmers(id) ON DELETE CASCADE,
    sale_date TEXT NOT NULL,
    mandi_id TEXT NOT NULL,
    buyer_name TEXT NOT NULL,
    quantity_kg REAL NOT NULL,
    price_per_kg REAL NOT NULL,
    expenses REAL NOT NULL,
    notes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS otps (
    phone TEXT PRIMARY KEY,
    code_hash TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    sent_count INTEGER NOT NULL,
    window_start INTEGER NOT NULL,
    last_sent INTEGER NOT NULL,
    email TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS geo (
    query TEXT PRIMARY KEY,
    lat REAL,
    lon REAL,
    label TEXT NOT NULL,
    layer TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS distances (
    origin TEXT NOT NULL,
    market_id TEXT NOT NULL,
    km REAL NOT NULL,
    approximate INTEGER NOT NULL,
    PRIMARY KEY (origin, market_id)
);
CREATE TABLE IF NOT EXISTS market_prices (
    market_id TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    price_date TEXT NOT NULL,
    variety TEXT NOT NULL,
    modal_price REAL NOT NULL,
    is_sample INTEGER NOT NULL,
    PRIMARY KEY (market_id, price_date, variety)
);
"""

# Columns added to the farmers table after the first version
NEW_COLUMNS = ("state", "district", "address", "pincode", "email")


@contextmanager
def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:  # saves on success, undoes on error
            yield conn
    finally:
        conn.close()


def init() -> None:
    with connect() as conn:
        old = {row["name"] for row in conn.execute("PRAGMA table_info(otps)")}
        if old and "email" not in old:
            conn.execute("DROP TABLE otps")  # holds only short-lived codes
        conn.executescript(SCHEMA)
        have = {row["name"] for row in conn.execute("PRAGMA table_info(farmers)")}
        for column in NEW_COLUMNS:  # keeps accounts made with the earlier version
            if column not in have:
                conn.execute(f"ALTER TABLE farmers ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

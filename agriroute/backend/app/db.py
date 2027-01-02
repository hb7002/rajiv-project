"""PostgreSQL with an offline SQLite fallback for farmers, logins and sale records.

Every query uses ? placeholders, which prevents SQL injection.
"""
import sqlite3
import time
from contextlib import contextmanager

import psycopg

from app import config

IntegrityError = (sqlite3.IntegrityError, psycopg.IntegrityError)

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
    notes TEXT NOT NULL,
    commodity TEXT NOT NULL DEFAULT 'Onion'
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
CREATE TABLE IF NOT EXISTS preferences (
    farmer_id INTEGER PRIMARY KEY REFERENCES farmers(id) ON DELETE CASCADE,
    language TEXT NOT NULL DEFAULT 'en',
    sms_crop TEXT
);
CREATE TABLE IF NOT EXISTS sms_runs (
    farmer_id INTEGER REFERENCES farmers(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    status TEXT NOT NULL,
    PRIMARY KEY (farmer_id, day)
);
CREATE TABLE IF NOT EXISTS replies (
    token TEXT PRIMARY KEY,
    expires INTEGER NOT NULL,
    audio BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS district_months (
    commodity TEXT NOT NULL, state TEXT NOT NULL, district TEXT NOT NULL,
    month_key TEXT NOT NULL, median_price REAL NOT NULL, observations INTEGER NOT NULL,
    PRIMARY KEY (commodity, state, district, month_key)
);
CREATE TABLE IF NOT EXISTS market_prices (
    commodity TEXT NOT NULL,
    market_id TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    price_date TEXT NOT NULL,
    variety TEXT NOT NULL,
    modal_price REAL NOT NULL,
    is_sample INTEGER NOT NULL,
    PRIMARY KEY (commodity, market_id, price_date, variety)
);
"""

# Columns added to the farmers table after the first version
NEW_COLUMNS = ("state", "district", "address", "pincode", "email")


class Record(tuple):
    """Support both column names and tuple unpacking like sqlite3.Row."""
    def keys(self):
        return self.columns.keys()

    def __getitem__(self, key):
        return super().__getitem__(self.columns[key] if isinstance(key, str) else key)


def _records(cursor):
    columns = {col.name: i for i, col in enumerate(cursor.description or ())}

    def build(values):
        row = Record(values)
        row.columns = columns
        return row
    return build


class Postgres:
    def __init__(self, connection):
        self.raw = connection

    def execute(self, sql, params=()):
        return self.raw.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql, rows):
        with self.raw.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)


def serialize(conn, table):
    # Only fixed internal table names are accepted.
    if table not in ("otps", "market_prices"):
        raise ValueError("Invalid lock target")
    if isinstance(conn, Postgres):
        conn.execute(f"LOCK TABLE {table} IN SHARE ROW EXCLUSIVE MODE")
    else:
        conn.execute("BEGIN IMMEDIATE")


def _open_postgres():
    # Only retry initial DNS resolution. Never replay a transaction or email.
    for delay in (0, 0.5, 1, 2):
        if delay:
            time.sleep(delay)
        try:
            return psycopg.connect(config.DATABASE_URL, row_factory=_records,
                                   connect_timeout=10, prepare_threshold=None)
        except psycopg.OperationalError as exc:
            if delay == 2 or not any(marker in str(exc).lower() for marker in
                                     ("resolve host", "getaddrinfo", "name resolution")):
                raise


@contextmanager
def connect():
    if config.DATABASE_URL:
        with _open_postgres() as pg:
            yield Postgres(pg)
        return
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
        if isinstance(conn, Postgres):
            conn.execute("SELECT pg_advisory_xact_lock(742105)")
            schema = (SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
                      .replace(" BLOB ", " BYTEA ").replace(" REAL", " DOUBLE PRECISION")
                      .replace("DEFAULT CURRENT_TIMESTAMP", "DEFAULT (CURRENT_TIMESTAMP::text)"))
            for statement in schema.split(";"):
                if statement.strip():
                    conn.execute(statement)
            conn.execute("ALTER TABLE sales ADD COLUMN IF NOT EXISTS commodity TEXT NOT NULL DEFAULT 'Onion'")
            for column in NEW_COLUMNS:
                conn.execute(f"ALTER TABLE farmers ADD COLUMN IF NOT EXISTS {column} TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS by_region ON market_prices "
                         "(commodity, state, district, price_date)")
            return
        old = {row["name"] for row in conn.execute("PRAGMA table_info(otps)")}
        if old and "email" not in old:
            conn.execute("DROP TABLE otps")  # holds only short-lived codes
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(market_prices)")}
        if "commodity" not in columns:
            # Original importer was onion-only. Keep its history on upgrade.
            conn.execute("ALTER TABLE market_prices RENAME TO onion_prices")
            conn.execute(SCHEMA[SCHEMA.index("CREATE TABLE IF NOT EXISTS market_prices"):])
            conn.execute("INSERT INTO market_prices SELECT 'Onion', * FROM onion_prices")
            conn.execute("DROP TABLE onion_prices")
        conn.execute("CREATE INDEX IF NOT EXISTS by_region ON market_prices "
                     "(commodity, state, district, price_date)")
        if "commodity" not in {r["name"] for r in conn.execute("PRAGMA table_info(sales)")}:
            conn.execute("ALTER TABLE sales ADD COLUMN commodity TEXT NOT NULL DEFAULT 'Onion'")
        have = {row["name"] for row in conn.execute("PRAGMA table_info(farmers)")}
        for column in NEW_COLUMNS:  # keeps accounts made with the earlier version
            if column not in have:
                conn.execute(f"ALTER TABLE farmers ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

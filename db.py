"""Vyapar Voice - database layer.
 
Uses SQLite so the prototype runs anywhere with zero setup.
Swapping to MySQL/MongoDB only requires re-implementing these helpers.
"""
import os
import sqlite3
from datetime import datetime
 
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vyapar.db")
 
SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
item        TEXT UNIQUE NOT NULL,
quantity    REAL NOT NULL DEFAULT 0,
unit        TEXT NOT NULL DEFAULT 'units',
price       REAL NOT NULL DEFAULT 0,
updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sales (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
item        TEXT NOT NULL,
quantity    REAL NOT NULL,
unit        TEXT NOT NULL DEFAULT 'units',
amount      REAL NOT NULL DEFAULT 0,
customer    TEXT,
created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchases (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
item        TEXT NOT NULL,
quantity    REAL NOT NULL,
unit        TEXT NOT NULL DEFAULT 'units',
amount      REAL NOT NULL DEFAULT 0,
supplier    TEXT,
created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS expenses (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
description TEXT NOT NULL,
amount      REAL NOT NULL,
created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
name        TEXT UNIQUE NOT NULL,
phone       TEXT,
balance     REAL NOT NULL DEFAULT 0,
created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reminders (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
text        TEXT NOT NULL,
due_date    TEXT,
status      TEXT NOT NULL DEFAULT 'pending',
created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
id          INTEGER PRIMARY KEY AUTOINCREMENT,
customer    TEXT,
item        TEXT NOT NULL,
quantity    REAL NOT NULL DEFAULT 1,
amount      REAL NOT NULL DEFAULT 0,
status      TEXT NOT NULL DEFAULT 'new',
created_at  TEXT NOT NULL
);
"""
 
 
def now() -> str:
return datetime.now().isoformat(timespec="seconds")
 
 
def connect() -> sqlite3.Connection:
conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
return conn
 
 
def init_db(seed: bool = True) -> None:
conn = connect()
conn.executescript(SCHEMA)
conn.commit()
if seed and conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"] == 0:
_seed(conn)
conn.close()
 
 
def _seed(conn: sqlite3.Connection) -> None:
ts = now()
items = [
("rice", 50, "kg", 60),
("sugar", 30, "kg", 45),
("wheat flour", 40, "kg", 38),
("cooking oil", 20, "litre", 140),
("tea powder", 15, "kg", 320),
]
conn.executemany(
"INSERT INTO inventory (item, quantity, unit, price, updated_at) VALUES (?,?,?,?,?)",
[(i, q, u, p, ts) for i, q, u, p in items],
)
conn.executemany(
"INSERT INTO sales (item, quantity, unit, amount, customer, created_at) VALUES (?,?,?,?,?,?)",
[
("rice", 5, "kg", 300, "Ramesh", ts),
("sugar", 2, "kg", 90, "Sita", ts),
],
)
conn.executemany(
"INSERT INTO customers (name, phone, balance, created_at) VALUES (?,?,?,?)",
[("Ramesh", "9876543210", 200, ts), ("Sita", "9812345678", 0, ts)],
)
conn.executemany(
"INSERT INTO reminders (text, due_date, status, created_at) VALUES (?,?,?,?)",
[("Pay the supplier", ts[:10], "pending", ts)],
)
conn.commit()
 
 
# ---------------------------------------------------------------- helpers
 
def rows_to_dicts(rows) -> list:
return [dict(r) for r in rows]
 
 
def dashboard_stats() -> dict:
conn = connect()
today = datetime.now().strftime("%Y-%m-%d")
stats = {
"today_sales": conn.execute(
"SELECT COALESCE(SUM(amount),0) v FROM sales WHERE date(created_at)=?", (today,)
).fetchone()["v"],
"today_sale_count": conn.execute(
"SELECT COUNT(*) c FROM sales WHERE date(created_at)=?", (today,)
).fetchone()["c"],
"inventory_items": conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"],
"stock_units": conn.execute("SELECT COALESCE(SUM(quantity),0) v FROM inventory").fetchone()["v"],
"pending_reminders": conn.execute(
"SELECT COUNT(*) c FROM reminders WHERE status='pending'"
).fetchone()["c"],
"new_orders": conn.execute(
"SELECT COUNT(*) c FROM orders WHERE status='new'"
).fetchone()["c"],
"today_expenses": conn.execute(
"SELECT COALESCE(SUM(amount),0) v FROM expenses WHERE date(created_at)=?", (today,)
).fetchone()["v"],
"customers": conn.execute("SELECT COUNT(*) c FROM customers").fetchone()["c"],
}
conn.close()
return stats

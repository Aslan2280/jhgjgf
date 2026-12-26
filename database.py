import os
import sqlite3

DB_PATH = "database.sqlite3"


def init_db():
    need_init = not os.path.exists(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
        except Exception:
            pass

        try:
            conn.execute("PRAGMA foreign_keys = ON;")
        except Exception:
            pass

        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS json_data (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS checks (
            code TEXT PRIMARY KEY,
            creator_id TEXT NOT NULL,
            per_user REAL NOT NULL,
            remaining INTEGER NOT NULL,
            claimed TEXT DEFAULT '[]',
            password TEXT DEFAULT NULL
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS promos (
            name TEXT PRIMARY KEY,
            reward REAL NOT NULL,
            claimed TEXT DEFAULT '[]',
            remaining_activations INTEGER NOT NULL DEFAULT 0
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS exchange_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            order_type TEXT NOT NULL,
            price REAL NOT NULL,
            amount REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS banned (
            user_id INTEGER PRIMARY KEY,
            reason TEXT,
            created_at INTEGER DEFAULT (strftime('%s','now')),
            duration INTEGER
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id INTEGER PRIMARY KEY,
            permissions TEXT NOT NULL DEFAULT '{}',
            limits TEXT NOT NULL DEFAULT '{}',
            created_at INTEGER DEFAULT (strftime('%s','now'))
        )
        """)

        cursor.execute("PRAGMA table_info(admins)")
        admin_cols = {str(row[1] or "").strip() for row in cursor.fetchall()}
        if "permissions" not in admin_cols:
            cursor.execute(
                "ALTER TABLE admins ADD COLUMN permissions TEXT NOT NULL DEFAULT '{}'"
            )
        if "limits" not in admin_cols:
            cursor.execute(
                "ALTER TABLE admins ADD COLUMN limits TEXT NOT NULL DEFAULT '{}'"
            )
        if "created_at" not in admin_cols:
            cursor.execute(
                "ALTER TABLE admins ADD COLUMN created_at INTEGER DEFAULT (strftime('%s','now'))"
            )

        conn.commit()
    finally:
        conn.close()

    print(
        "Database initialized (json_data, users, bets, checks, promos, exchange_orders, banned, admins)"
    )


if __name__ == "__main__":
    init_db()

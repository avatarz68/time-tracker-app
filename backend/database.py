import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

_env_path = os.environ.get("DATABASE_PATH")
DB_PATH = Path(_env_path) if _env_path else Path(__file__).parent / "timetracker.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

@contextmanager
def db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

DEFAULT_CATEGORIES = [
    ("project",        "Projekt Work",      "#534AB7", "ti-briefcase",      1),
    ("sales",          "Sales & Marketing", "#0F6E56", "ti-speakerphone",   2),
    ("education",      "Education",         "#854F0B", "ti-school",         3),
    ("administration", "Administration",    "#5F5E5A", "ti-clipboard-list", 4),
]

def init_db():
    with db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS organizations (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT    NOT NULL UNIQUE,
                description TEXT    NOT NULL DEFAULT '',
                active      INTEGER NOT NULL DEFAULT 1,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS users (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                email           TEXT    NOT NULL UNIQUE,
                name            TEXT    NOT NULL,
                password        TEXT    NOT NULL,
                role            TEXT    NOT NULL DEFAULT 'user',
                organization_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL,
                created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS categories (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                slug       TEXT    NOT NULL UNIQUE,
                name       TEXT    NOT NULL,
                color      TEXT    NOT NULL DEFAULT '#534AB7',
                icon       TEXT    NOT NULL DEFAULT 'ti-tag',
                sort_order INTEGER NOT NULL DEFAULT 0,
                active     INTEGER NOT NULL DEFAULT 1,
                created_at TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS entries (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                category    TEXT    NOT NULL DEFAULT '',
                description TEXT    NOT NULL DEFAULT '',
                duration    INTEGER NOT NULL,
                date        TEXT    NOT NULL,
                started_at  TEXT    NOT NULL,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_entries_user ON entries(user_id);
            CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);
            CREATE INDEX IF NOT EXISTS idx_entries_cat  ON entries(category);
            CREATE INDEX IF NOT EXISTS idx_users_org    ON users(organization_id);
        """)

        count = conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO categories (slug, name, color, icon, sort_order) VALUES (?,?,?,?,?)",
                DEFAULT_CATEGORIES
            )

def migrate_db():
    with db() as conn:
        # 1. Remove CHECK constraint on entries.category
        schema = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='entries'"
        ).fetchone()
        if schema and "CHECK" in (schema["sql"] or ""):
            conn.executescript("""
                PRAGMA foreign_keys=OFF;
                ALTER TABLE entries RENAME TO _entries_old;
                CREATE TABLE entries (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    category    TEXT    NOT NULL DEFAULT '',
                    description TEXT    NOT NULL DEFAULT '',
                    duration    INTEGER NOT NULL,
                    date        TEXT    NOT NULL,
                    started_at  TEXT    NOT NULL,
                    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
                );
                INSERT INTO entries SELECT * FROM _entries_old;
                DROP TABLE _entries_old;
                CREATE INDEX IF NOT EXISTS idx_entries_user ON entries(user_id);
                CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(date);
                PRAGMA foreign_keys=ON;
            """)

        # 2. Add organization_id to users if missing
        cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "organization_id" not in cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN organization_id INTEGER REFERENCES organizations(id) ON DELETE SET NULL"
            )

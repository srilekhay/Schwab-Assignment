"""
Persistence layer for the URL shortener.

Uses SQLite because this is a prototype: SQLite needs zero setup (no server,
no credentials, one file on disk) which makes the whole project runnable by
anyone in seconds. See ARCHITECTURE.md for how this would change in
production (Postgres + a caching layer).
"""
import sqlite3
import os
from datetime import datetime, timezone
from contextlib import contextmanager

DB_PATH = os.path.join(os.path.dirname(__file__), "shortener.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS urls (
    short_code   TEXT PRIMARY KEY,
    long_url     TEXT NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clicks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    short_code   TEXT NOT NULL,
    clicked_at   TEXT NOT NULL,
    referrer     TEXT,
    FOREIGN KEY (short_code) REFERENCES urls (short_code)
);
"""


@contextmanager
def get_connection(db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _resolve(db_path):
    # NOTE: db_path defaults to None (not to DB_PATH) so that patching the
    # module-level DB_PATH at runtime (e.g. in tests, to point at a throwaway
    # DB file) actually takes effect. A default of `db_path: str = DB_PATH`
    # would bind the value once at import time and ignore later patches.
    return db_path if db_path is not None else DB_PATH


def init_db(db_path: str = None):
    with get_connection(_resolve(db_path)) as conn:
        conn.executescript(SCHEMA)


def save_url(short_code: str, long_url: str, db_path: str = None):
    with get_connection(_resolve(db_path)) as conn:
        conn.execute(
            "INSERT INTO urls (short_code, long_url, created_at) VALUES (?, ?, ?)",
            (short_code, long_url, datetime.now(timezone.utc).isoformat()),
        )


def get_url(short_code: str, db_path: str = None):
    with get_connection(_resolve(db_path)) as conn:
        row = conn.execute(
            "SELECT * FROM urls WHERE short_code = ?", (short_code,)
        ).fetchone()
        return dict(row) if row else None


def code_exists(short_code: str, db_path: str = None) -> bool:
    return get_url(short_code, _resolve(db_path)) is not None


def record_click(short_code: str, referrer: str = None, db_path: str = None):
    with get_connection(_resolve(db_path)) as conn:
        conn.execute(
            "INSERT INTO clicks (short_code, clicked_at, referrer) VALUES (?, ?, ?)",
            (short_code, datetime.now(timezone.utc).isoformat(), referrer),
        )


def get_click_stats(short_code: str, db_path: str = None):
    with get_connection(_resolve(db_path)) as conn:
        total = conn.execute(
            "SELECT COUNT(*) as c FROM clicks WHERE short_code = ?", (short_code,)
        ).fetchone()["c"]
        recent = conn.execute(
            "SELECT clicked_at, referrer FROM clicks WHERE short_code = ? "
            "ORDER BY clicked_at DESC LIMIT 10",
            (short_code,),
        ).fetchall()
        return {
            "short_code": short_code,
            "total_clicks": total,
            "recent_clicks": [dict(r) for r in recent],
        }

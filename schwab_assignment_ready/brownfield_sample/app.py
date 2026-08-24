"""
brownfield_sample/app.py

This is a deliberately SIMPLE, already-existing URL shortener service
that a previous engineer wrote. It only supports create + redirect.
It has NO analytics/click-tracking at all.

This file plays the role of "the existing codebase" for the brownfield
example: the requirement given to the agentic system is
"Add click analytics to the existing URL shortener", and the system is
expected to read this file first, understand what's already there, and
figure out what needs to change -- rather than starting from scratch.

Do not confuse this with url_shortener/app.py, which is the finished,
already-has-analytics service (the greenfield deliverable).
"""
import sqlite3
import os
import hashlib

DB_PATH = os.path.join(os.path.dirname(__file__), "legacy_shortener.db")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS urls (short_code TEXT PRIMARY KEY, long_url TEXT NOT NULL)"
    )
    conn.commit()
    conn.close()


def shorten(long_url: str) -> str:
    code = hashlib.md5(long_url.encode()).hexdigest()[:6]
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR IGNORE INTO urls (short_code, long_url) VALUES (?, ?)",
        (code, long_url),
    )
    conn.commit()
    conn.close()
    return code


def resolve(short_code: str):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT long_url FROM urls WHERE short_code = ?", (short_code,)
    ).fetchone()
    conn.close()
    return row[0] if row else None

from src.paths import ROOT

import sqlite3
import time

DATABASE = str(ROOT / "data/nonce_cache.db")
MAX_NONCES = 1024


def initialize_database():
    with sqlite3.connect(DATABASE, timeout=5) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS used_nonces (
                nonce TEXT PRIMARY KEY,
                expires_at INTEGER NOT NULL
            )
        """)


def reserve_nonce(nonce, expires_at):
    now = int(time.time())

    with sqlite3.connect(DATABASE, timeout=5) as conn:
        # Begin a write transaction to make the
        # check and reservation atomic.
        conn.execute("BEGIN IMMEDIATE")

        # Remove only expired entries.
        conn.execute(
            "DELETE FROM used_nonces WHERE expires_at < ?",
            (now,)
        )

        # Reject a nonce already recorded.
        existing = conn.execute(
            "SELECT 1 FROM used_nonces WHERE nonce = ?",
            (nonce,)
        ).fetchone()

        if existing:
            return False, "duplicate_nonce"

        count = conn.execute(
            "SELECT COUNT(*) FROM used_nonces"
        ).fetchone()[0]

        # Never evict unexpired nonces just to make room.
        if count >= MAX_NONCES:
            return False, "nonce_cache_full"

        conn.execute(
            """
            INSERT INTO used_nonces (nonce, expires_at)
            VALUES (?, ?)
            """,
            (nonce, expires_at)
        )

    return True, "reserved"

"""
Postgres (Neon) persistence layer.

Replaces the original bot's persistence.py (which wrote game_state.json to
local disk). Same idea, same datetime-safe encoding, different backend:
- one singleton row holds the whole game_state as a JSON string (matches
  the original "one big dict, atomically saved" design used by the bot)
- users / user_roles tables replace Discord's role system

Neon requires SSL; the connection string from the Neon dashboard already
includes `sslmode=require`, so nothing special is needed here beyond
reading DATABASE_URL.
"""
import json
import os
import threading
from datetime import datetime

import psycopg2
import psycopg2.extras
import psycopg2.pool

DATABASE_URL = os.environ.get("DATABASE_URL", "")

_pool = None
_pool_lock = threading.Lock()

_DT_MARKER = "__datetime__"


def _json_default(obj):
    if isinstance(obj, datetime):
        return {_DT_MARKER: obj.isoformat()}
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _json_object_hook(d):
    if _DT_MARKER in d:
        return datetime.fromisoformat(d[_DT_MARKER])
    return d


def dumps(obj) -> str:
    return json.dumps(obj, default=_json_default)


def loads(text: str):
    return json.loads(text, object_hook=_json_object_hook)


def get_pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                if not DATABASE_URL:
                    raise RuntimeError(
                        "DATABASE_URL is not set. Point it at your Neon connection string, "
                        "e.g. postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require"
                    )
                _pool = psycopg2.pool.SimpleConnectionPool(1, 10, dsn=DATABASE_URL)
    return _pool


class conn_cursor:
    """Small context manager: checkout a pooled connection, hand back a cursor, commit/rollback."""

    def __enter__(self):
        self.conn = get_pool().getconn()
        self.cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        return self.cur

    def __exit__(self, exc_type, exc, tb):
        try:
            if exc_type is None:
                self.conn.commit()
            else:
                self.conn.rollback()
        finally:
            self.cur.close()
            get_pool().putconn(self.conn)


def init_db():
    """Create tables if they don't exist yet. Safe to call on every boot."""
    with conn_cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_roles (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                PRIMARY KEY (user_id, role)
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS game_state (
                id INTEGER PRIMARY KEY DEFAULT 1,
                data TEXT NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                CONSTRAINT single_row CHECK (id = 1)
            )
        """)


# ---------------------------------------------------------------------------
# game_state
# ---------------------------------------------------------------------------

def load_state():
    """Return the saved state dict, or None if no save exists yet."""
    with conn_cursor() as cur:
        cur.execute("SELECT data FROM game_state WHERE id = 1")
        row = cur.fetchone()
        if row is None:
            return None
        try:
            return loads(row["data"])
        except (json.JSONDecodeError, TypeError) as e:
            print(f"WARNING: failed to parse saved game_state ({e}); starting fresh.")
            return None


def save_state(state: dict) -> None:
    text = dumps(state)
    with conn_cursor() as cur:
        cur.execute("""
            INSERT INTO game_state (id, data, updated_at) VALUES (1, %s, now())
            ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data, updated_at = now()
        """, (text,))


def merge_loaded_state(default_state: dict, loaded_state: dict) -> dict:
    """Shallow top-level merge, same semantics as the original bot's persistence.py."""
    merged = dict(default_state)
    for key, value in loaded_state.items():
        merged[key] = value
    return merged


# ---------------------------------------------------------------------------
# users / roles
# ---------------------------------------------------------------------------

def create_user(username: str, password_hash: str, roles=None):
    with conn_cursor() as cur:
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id",
            (username, password_hash),
        )
        user_id = cur.fetchone()["id"]
        for role in (roles or []):
            cur.execute(
                "INSERT INTO user_roles (user_id, role) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (user_id, role),
            )
        return user_id


def get_user_by_username(username: str):
    with conn_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE username = %s", (username,))
        return cur.fetchone()


def get_user_by_id(user_id: int):
    with conn_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        return cur.fetchone()


def get_user_roles(user_id: int):
    with conn_cursor() as cur:
        cur.execute("SELECT role FROM user_roles WHERE user_id = %s ORDER BY role", (user_id,))
        return [r["role"] for r in cur.fetchall()]


def list_users_with_roles():
    with conn_cursor() as cur:
        cur.execute("SELECT id, username, created_at FROM users ORDER BY username")
        users = cur.fetchall()
        for u in users:
            cur.execute("SELECT role FROM user_roles WHERE user_id = %s ORDER BY role", (u["id"],))
            u["roles"] = [r["role"] for r in cur.fetchall()]
        return users


def add_role(user_id: int, role: str):
    with conn_cursor() as cur:
        cur.execute(
            "INSERT INTO user_roles (user_id, role) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (user_id, role),
        )


def remove_role(user_id: int, role: str):
    with conn_cursor() as cur:
        cur.execute("DELETE FROM user_roles WHERE user_id = %s AND role = %s", (user_id, role))


def count_users() -> int:
    with conn_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM users")
        return cur.fetchone()["c"]


def set_password(user_id: int, password_hash: str):
    with conn_cursor() as cur:
        cur.execute("UPDATE users SET password_hash = %s WHERE id = %s", (password_hash, user_id))

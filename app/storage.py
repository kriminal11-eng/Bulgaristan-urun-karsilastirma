"""SQLite tabanlı önbellek ve ürün kütüphanesi.

- search_cache : (mağaza, sorgu) -> son sonuçlar. Aynı aramayı tekrar
                 yaptığınızda siteler yeniden sorgulanmaz (TTL dolana kadar).
- products     : şimdiye kadar görülen tüm ürünler (kütüphane). İnternete
                 çıkmadan anında arama yapılabilir.
- price_history: ürün başına günlük fiyat geçmişi.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import date
from pathlib import Path
from typing import Optional

from .matching import translit
from .models import Offer

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "fiyatlar.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS search_cache (
    store TEXT NOT NULL,
    query TEXT NOT NULL,
    fetched_at REAL NOT NULL,
    offers TEXT NOT NULL,
    PRIMARY KEY (store, query)
);
CREATE TABLE IF NOT EXISTS products (
    store TEXT NOT NULL,
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    name_norm TEXT NOT NULL,
    data TEXT NOT NULL,
    best_price REAL,
    first_seen REAL NOT NULL,
    last_seen REAL NOT NULL,
    PRIMARY KEY (store, url, name)
);
CREATE INDEX IF NOT EXISTS idx_products_norm ON products(name_norm);
CREATE TABLE IF NOT EXISTS price_history (
    store TEXT NOT NULL,
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    day TEXT NOT NULL,
    price REAL,
    card_price REAL,
    best_price REAL,
    PRIMARY KEY (store, url, name, day)
);
"""


class Storage:
    def __init__(self, path: Path = DB_PATH):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.executescript(_SCHEMA)
        self._lock = threading.Lock()

    # --- arama önbelleği -------------------------------------------------
    def get_cached(self, store: str, query: str, ttl: int) -> Optional[tuple[float, list[Offer]]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT fetched_at, offers FROM search_cache WHERE store=? AND query=?",
                (store, query.lower().strip()),
            ).fetchone()
        if not row or time.time() - row[0] > ttl:
            return None
        return row[0], [Offer.from_dict(d) for d in json.loads(row[1])]

    def put_cached(self, store: str, query: str, offers: list[Offer]) -> None:
        now = time.time()
        payload = json.dumps([o.to_dict() for o in offers], ensure_ascii=False)
        today = date.today().isoformat()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO search_cache VALUES (?,?,?,?)",
                (store, query.lower().strip(), now, payload),
            )
            for o in offers:
                d = json.dumps(o.to_dict(), ensure_ascii=False)
                self._conn.execute(
                    """INSERT INTO products VALUES (?,?,?,?,?,?,?,?)
                       ON CONFLICT(store,url,name) DO UPDATE SET
                         data=excluded.data, best_price=excluded.best_price,
                         last_seen=excluded.last_seen""",
                    (o.store, o.url, o.name, translit(o.name), d, o.best_price, now, now),
                )
                self._conn.execute(
                    "INSERT OR REPLACE INTO price_history VALUES (?,?,?,?,?,?,?)",
                    (o.store, o.url, o.name, today, o.price, o.card_price, o.best_price),
                )

    def clear_cache(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM search_cache")

    # --- kütüphane -------------------------------------------------------
    def library_candidates(self, words: list[str], limit: int = 3000) -> list[tuple[Offer, float]]:
        """Adında verilen kelimelerden en az biri geçen ürünler (ön eleme)."""
        sql = "SELECT data, last_seen FROM products"
        args: list = []
        if words:
            sql += " WHERE " + " OR ".join("name_norm LIKE ?" for _ in words)
            args = [f"%{w}%" for w in words]
        sql += " ORDER BY last_seen DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
        return [(Offer.from_dict(json.loads(r[0])), r[1]) for r in rows]

    def history(self, store: str, url: str, name: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT day, price, card_price, best_price FROM price_history "
                "WHERE store=? AND url=? AND name=? ORDER BY day",
                (store, url, name),
            ).fetchall()
        return [dict(day=r[0], price=r[1], card_price=r[2], best_price=r[3]) for r in rows]

    def stats(self) -> dict:
        with self._lock:
            n = self._conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            per = self._conn.execute(
                "SELECT store, COUNT(*) FROM products GROUP BY store").fetchall()
            q = self._conn.execute("SELECT COUNT(*) FROM search_cache").fetchone()[0]
        return {"products": n, "per_store": dict(per), "cached_searches": q}

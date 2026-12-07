"""Arama motoru: tüm mağazaları paralel sorgular, önbelleği kullanır,
sonuçları sorguyla eşleştirip sıralar."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import httpx

from .matching import match, parse_query
from .models import Offer
from .scrapers import build_scrapers
from .scrapers.base import DEFAULT_HEADERS, Scraper, ScraperError
from .storage import Storage

log = logging.getLogger(__name__)
STORE_TIMEOUT = 30


class Engine:
    def __init__(self, storage: Storage):
        self.storage = storage
        self.client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS, timeout=httpx.Timeout(25.0),
            follow_redirects=True, http2=False,
        )
        self.scrapers: list[Scraper] = build_scrapers(self.client)

    async def close(self) -> None:
        await self.client.aclose()

    def stores(self) -> list[dict]:
        return [{"id": s.id, "name": s.name, "color": s.color, "homepage": s.homepage}
                for s in self.scrapers]

    async def _run_one(self, s: Scraper, site_query: str, refresh: bool) -> dict:
        t0 = time.time()
        status = {"id": s.id, "name": s.name, "ok": True, "error": "", "cached": False,
                  "count": 0, "ms": 0, "fetched_at": None}
        cached = None if refresh else self.storage.get_cached(s.id, site_query, s.cache_ttl)
        if cached:
            fetched_at, offers = cached
            status.update(cached=True, fetched_at=fetched_at)
        else:
            try:
                offers = await asyncio.wait_for(s.search(site_query), STORE_TIMEOUT)
                self.storage.put_cached(s.id, site_query, offers)
                status["fetched_at"] = time.time()
            except ScraperError as e:
                offers, status["ok"], status["error"] = [], False, str(e)
            except asyncio.TimeoutError:
                offers, status["ok"], status["error"] = [], False, f"{s.name} zaman aşımı."
            except Exception as e:  # beklenmeyen hata: tüm aramayı bozmasın
                log.exception("%s hatası", s.id)
                offers, status["ok"] = [], False
                status["error"] = f"{s.name}: {type(e).__name__}: {e}"
        status["ms"] = int((time.time() - t0) * 1000)
        status["_offers"] = offers
        return status

    async def search(self, raw: str, refresh: bool = False,
                     stores: Optional[list[str]] = None) -> dict:
        q = parse_query(raw)
        active = [s for s in self.scrapers if not stores or s.id in stores]
        statuses = await asyncio.gather(*(self._run_one(s, q.site_query, refresh) for s in active))

        results = []
        for st in statuses:
            offers: list[Offer] = st.pop("_offers")
            n = 0
            for o in offers:
                m = match(q, o.name, o.volume_l)
                if not m.ok:
                    continue
                d = o.to_dict()
                d["volume_match"] = m.volume_match
                d["age_match"] = m.age_match
                results.append(d)
                n += 1
            st["count"] = n
            st["raw_count"] = len(offers)
        results.sort(key=lambda d: (d["best_price"] is None, d["best_price"] or 0))
        return {"query": q.to_dict(), "stores": statuses, "results": results}

    def library(self, raw: str) -> dict:
        """İnternete çıkmadan, daha önce görülmüş ürünler arasında arama."""
        q = parse_query(raw)
        words = q.keywords or q.categories
        results = []
        for o, last_seen in self.storage.library_candidates(words):
            m = match(q, o.name, o.volume_l)
            if not m.ok:
                continue
            d = o.to_dict()
            d["volume_match"] = m.volume_match
            d["age_match"] = m.age_match
            d["last_seen"] = last_seen
            results.append(d)
        results.sort(key=lambda d: (d["best_price"] is None, d["best_price"] or 0))
        return {"query": q.to_dict(), "results": results, "stats": self.storage.stats()}

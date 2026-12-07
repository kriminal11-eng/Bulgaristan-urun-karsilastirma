"""Mağaza adaptörleri için temel sınıf.

Yeni bir site eklemek için bu klasöre bir dosya ekleyip `Scraper` sınıfından
türetin, `search()` metodunu yazın ve `app/scrapers/__init__.py` içindeki
listeye ekleyin. WooCommerce veya Shopify tabanlı siteler için kod yazmanıza
gerek yok: `sites.json` dosyasına eklemeniz yeterli (README'ye bakın).
"""
from __future__ import annotations

import re
from typing import Optional

import httpx

from ..models import Offer

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept-Language": "bg-BG,bg;q=0.9,en;q=0.8",
}


class ScraperError(Exception):
    """Kullanıcıya gösterilecek, anlaşılır hata."""


class Scraper:
    id: str = ""
    name: str = ""
    color: str = "#555"          # arayüzde mağaza rozeti rengi
    homepage: str = ""
    # Bazı kaynaklar (Billa, Kaufland broşürleri) haftalık değişir: daha uzun önbellek.
    cache_ttl: int = 6 * 3600

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def search(self, query: str) -> list[Offer]:  # pragma: no cover
        raise NotImplementedError

    # --- yardımcılar -----------------------------------------------------
    async def get(self, url: str, **kw) -> httpx.Response:
        r = await self.client.get(url, **kw)
        self._check(r)
        return r

    async def post(self, url: str, **kw) -> httpx.Response:
        r = await self.client.post(url, **kw)
        self._check(r)
        return r

    def _check(self, r: httpx.Response) -> None:
        if r.status_code == 403 and (
            "cf-mitigated" in r.headers or "Just a moment" in r.text[:2000]
        ):
            raise ScraperError(
                f"{self.name} otomatik erişimi engelliyor (Cloudflare koruması)."
            )
        if r.status_code >= 400:
            raise ScraperError(f"{self.name} HTTP {r.status_code} döndürdü.")


def parse_price(text: str | None) -> Optional[float]:
    """'38,99 €', '1 234.50 лв.' gibi metinlerden sayı çıkarır."""
    if not text:
        return None
    t = text.replace("\xa0", " ")
    m = re.search(r"(\d{1,3}(?:[ .]\d{3})*(?:[.,]\d{1,2})|\d+(?:[.,]\d{1,2})?)", t)
    if not m:
        return None
    num = m.group(1).replace(" ", "")
    if "," in num and "." in num:
        num = num.replace(".", "").replace(",", ".")
    else:
        num = num.replace(",", ".")
    try:
        return round(float(num), 2)
    except ValueError:
        return None


def to_float(v) -> Optional[float]:
    if v in (None, ""):
        return None
    try:
        return round(float(str(v).replace(",", ".")), 2)
    except ValueError:
        return None

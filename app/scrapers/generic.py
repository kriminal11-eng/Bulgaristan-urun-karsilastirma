"""Kod yazmadan site eklemek için genel adaptörler.

`sites.json` içinde tanımlanır:

    {"id": "ornek", "name": "Örnek Shop", "type": "woocommerce",
     "base_url": "https://ornek.bg", "color": "#7b2"}

Desteklenen tipler:
- woocommerce : WordPress/WooCommerce Store API (/wp-json/wc/store/v1/products)
- shopify     : Shopify arama önerileri (/search/suggest.json)
"""
from __future__ import annotations

from ..matching import parse_volume
from ..models import Offer
from .base import Scraper, ScraperError, to_float


class WooCommerce(Scraper):
    def __init__(self, client, cfg: dict):
        super().__init__(client)
        self.id = cfg["id"]
        self.name = cfg.get("name", self.id)
        self.color = cfg.get("color", "#7f54b3")
        self.base = cfg["base_url"].rstrip("/")
        self.homepage = self.base

    async def search(self, query: str) -> list[Offer]:
        r = await self.get(self.base + "/wp-json/wc/store/v1/products",
                           params={"search": query, "per_page": "50"})
        try:
            items = r.json()
        except ValueError:
            raise ScraperError(f"{self.name}: WooCommerce API yanıtı okunamadı.")
        offers = []
        for it in items:
            pr = it.get("prices") or {}
            minor = int(pr.get("currency_minor_unit") or 2)
            div = 10 ** minor

            def cv(v):
                f = to_float(v)
                return round(f / div, 2) if f is not None else None
            price = cv(pr.get("price"))
            regular = cv(pr.get("regular_price"))
            name = it.get("name") or ""
            imgs = it.get("images") or []
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name, price=price,
                old_price=regular if regular and price and regular > price else None,
                url=it.get("permalink") or self.base,
                image=(imgs[0].get("thumbnail") or imgs[0].get("src")) if imgs else "",
                volume_l=parse_volume(name),
                currency=pr.get("currency_code") or "EUR",
            ))
        return offers


class Shopify(Scraper):
    def __init__(self, client, cfg: dict):
        super().__init__(client)
        self.id = cfg["id"]
        self.name = cfg.get("name", self.id)
        self.color = cfg.get("color", "#5e8e3e")
        self.base = cfg["base_url"].rstrip("/")
        self.homepage = self.base

    async def search(self, query: str) -> list[Offer]:
        r = await self.get(self.base + "/search/suggest.json", params={
            "q": query, "resources[type]": "product", "resources[limit]": "10"})
        prods = (((r.json().get("resources") or {}).get("results") or {}).get("products")) or []
        offers = []
        for p in prods:
            price = to_float(p.get("price"))
            cmp_ = to_float(p.get("compare_at_price_max"))
            name = p.get("title") or ""
            url = p.get("url") or ""
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name, price=price,
                old_price=cmp_ if cmp_ and price and cmp_ > price else None,
                url=self.base + url if url.startswith("/") else (url or self.base),
                image=p.get("image") or "", volume_l=parse_volume(name),
            ))
        return offers


GENERIC_TYPES = {"woocommerce": WooCommerce, "shopify": Shopify}

"""Lidl (lidl.bg): sitenin arama API'si (JSON).

Lidl, eşleşme az olduğunda alakasız ürünlerle listeyi dolduruyor; gerçek
eşleşme sayısı `xPayload.keywordResults.num_items_found` alanında geliyor.
"Lidl Plus" fiyatı kart fiyatı olarak gösterilir.
"""
from __future__ import annotations

from ..matching import parse_volume
from ..models import Offer
from .base import Scraper, to_float

BASE = "https://www.lidl.bg"


class Lidl(Scraper):
    id = "lidl"
    name = "Lidl"
    color = "#0050aa"
    homepage = BASE

    async def search(self, query: str) -> list[Offer]:
        params = {
            "q": query, "locale": "bg_BG", "assortment": "BG",
            "version": "v2.0.0", "fetchsize": "60",
        }
        r = await self.get(BASE + "/q/api/search", params=params)
        d = r.json()
        items = d.get("items") or []
        found = ((d.get("xPayload") or {}).get("keywordResults") or {}).get("num_items_found")
        if isinstance(found, int):
            items = items[:found]

        offers = []
        for it in items:
            g = (it.get("gridbox") or {}).get("data") or {}
            title = g.get("fullTitle") or g.get("title") or ""
            pr = g.get("price") or {}
            pack = ((pr.get("packaging") or {}).get("text")) or ""

            price = to_float(pr.get("price"))
            disc = pr.get("discount") or {}
            old = to_float(disc.get("deletedPrice"))

            card = None
            plus_text = ""
            for lp in g.get("lidlPlus") or []:
                lpp = lp.get("price") or {}
                card = to_float(lpp.get("price"))
                pack = pack or ((lpp.get("packaging") or {}).get("text")) or ""
                plus_text = " ".join(x for x in [lp.get("lidlPlusText"), lp.get("highlightText")] if x)
                old = old or to_float((lpp.get("discount") or {}).get("deletedPrice"))
                break
            # Not: bazı ürünlerde sadece Lidl Plus fiyatı var (price None kalır).
            name = title + (f" ({pack})" if pack else "")
            path = g.get("canonicalUrl") or g.get("canonicalPath") or ""
            img = g.get("image") or ""
            promo = plus_text
            if disc.get("percentageDiscount") and disc.get("showDiscount"):
                promo = (promo + " " if promo else "") + f"-{disc['percentageDiscount']}%"
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name,
                price=price, old_price=old,
                card_price=card, card_label="Lidl Plus ile" if card else "",
                url=BASE + path if path.startswith("/") else (path or BASE),
                image=img, volume_l=parse_volume(pack) or parse_volume(title),
                promo_text=promo,
            ))
        return offers

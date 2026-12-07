"""Kaufland (kaufland.bg): online mağaza yok; sitenin arama sayfası haftalık
kampanyalardaki ürünleri listeler. HTML içindeki ürün kartları ayrıştırılır.

- Normal kampanya fiyatı:     .k-product-tile__pricetags-normal
- Kaufland Card fiyatı:       .k-product-tile__pricetags-loyalty
- "ВЗЕМИ 1+1 БЕЗПЛАТНО" gibi çoklu alımlar: .k-product-tile__promo
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..matching import parse_volume
from ..models import MultiBuy, Offer
from .base import Scraper, parse_price

BASE = "https://www.kaufland.bg"


def _txt(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


class Kaufland(Scraper):
    id = "kaufland"
    name = "Kaufland"
    color = "#e10915"
    homepage = BASE

    async def search(self, query: str) -> list[Offer]:
        r = await self.get(BASE + "/tursene.html", params={"q": query})
        soup = BeautifulSoup(r.text, "html.parser")
        offers = []
        seen = set()
        for a in soup.select("a.k-product-tile"):
            href = a.get("href") or ""
            title = _txt(a.select_one(".k-product-tile__title"))
            subtitle = _txt(a.select_one(".k-product-tile__subtitle"))
            unit = _txt(a.select_one(".k-product-tile__unit-price"))
            promo = _txt(a.select_one(".k-product-tile__promo"))
            valid = _txt(a.select_one(".k-eye-catcher"))
            name = " ".join(x for x in [title, subtitle] if x)
            if unit:
                name += f" ({unit})"
            key = (href, name)
            if key in seen:
                continue
            seen.add(key)

            price = old = card = None
            normal = a.select_one(".k-product-tile__pricetags-normal")
            if normal:
                price = parse_price(_txt(normal.select_one(".k-price-tag__price")))
                old = parse_price(_txt(normal.select_one(".k-price-tag__old-price")))
            loyal = a.select_one(".k-product-tile__pricetags-loyalty")
            if loyal:
                card = parse_price(_txt(loyal.select_one(".k-price-tag__price")))
                if price is None:  # sadece kartla indirimli: eski fiyat = normal fiyat
                    price = parse_price(_txt(loyal.select_one(".k-price-tag__old-price")))

            multi = []
            m = re.search(r"(\d+)\s*\+\s*(\d+)", promo)
            base_for_multi = price if price is not None else card
            if m and base_for_multi:
                pay, free = int(m.group(1)), int(m.group(2))
                qty = pay + free
                multi.append(MultiBuy(qty=qty, unit_price=round(base_for_multi * pay / qty, 2),
                                      label=f"{pay}+{free} bedava"))

            img = a.select_one("img")
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name,
                price=price, old_price=old,
                card_price=card if card != price else None,
                card_label="Kaufland Card ile" if card else "",
                multi_buy=multi,
                url=BASE + href if href.startswith("/") else (href if href.startswith("http") else BASE),
                image=(img.get("src") if img else "") or "",
                volume_l=parse_volume(unit) or parse_volume(name),
                promo_text=promo, valid_text=valid,
            ))
        return offers

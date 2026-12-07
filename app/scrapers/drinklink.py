"""DrinkLink (drinklink.bg).

Not: drinklink.bg Cloudflare bot koruması kullanıyor ve otomatik istekleri
"Just a moment..." sayfasıyla engelliyor. Bu adaptör normal bir istek gönderir
(önce WooCommerce Store API, olmazsa sitenin arama sayfası); site engellerse
arayüzde bu durum açıkça gösterilir. Koruma kaldırılırsa veya ev
bağlantınızdan erişim açıksa kendiliğinden çalışır.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from ..matching import parse_volume
from ..models import Offer
from .base import Scraper, ScraperError, parse_price
from .generic import WooCommerce

BASE = "https://drinklink.bg"


class DrinkLink(Scraper):
    id = "drinklink"
    name = "DrinkLink"
    color = "#8b1e3f"
    homepage = BASE

    async def search(self, query: str) -> list[Offer]:
        woo = WooCommerce(self.client, {"id": self.id, "name": self.name, "base_url": BASE})
        try:
            return await woo.search(query)
        except ScraperError as e:
            if "Cloudflare" in str(e):
                raise
        # Yedek: klasik WooCommerce arama sayfası
        r = await self.get(BASE + "/", params={"s": query, "post_type": "product"})
        soup = BeautifulSoup(r.text, "html.parser")
        offers = []
        for li in soup.select("li.product, div.product"):
            a = li.select_one("a[href]")
            title = li.select_one(".woocommerce-loop-product__title, h2, h3")
            if not a or not title:
                continue
            name = title.get_text(" ", strip=True)
            ins = li.select_one(".price ins .amount") or li.select_one(".price .amount")
            dele = li.select_one(".price del .amount")
            img = li.select_one("img")
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name,
                price=parse_price(ins.get_text() if ins else ""),
                old_price=parse_price(dele.get_text() if dele else ""),
                url=a["href"], image=(img.get("src") if img else "") or "",
                volume_l=parse_volume(name),
            ))
        if not offers and re.search(r"cloudflare|captcha", r.text[:5000], re.I):
            raise ScraperError("DrinkLink otomatik erişimi engelliyor (Cloudflare koruması).")
        return offers

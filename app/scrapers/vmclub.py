"""VM Club (vmclub.bg): sitenin hızlı arama uç noktası (JSON).

Her ürünle birlikte `loyaltyDiscounts.offerPriceIbclVAT` alanında VM Club
kartı fiyatı geliyor.
"""
from __future__ import annotations

import re
import time

from ..matching import parse_volume
from ..models import Offer
from .base import Scraper, ScraperError, to_float

BASE = "https://vmclub.bg"


class VMClub(Scraper):
    id = "vmclub"
    name = "VM Club"
    color = "#0a2a8a"
    homepage = BASE

    _token: str | None = None
    _token_time: float = 0

    async def _csrf(self) -> str:
        # Laravel CSRF jetonu: ana sayfadan alınır, oturum çerezi istemcide kalır.
        if VMClub._token and time.time() - VMClub._token_time < 1800:
            return VMClub._token
        r = await self.get(BASE + "/")
        m = re.search(r'name="csrf-token" content="([^"]+)"', r.text)
        if not m:
            raise ScraperError("VM Club: CSRF jetonu bulunamadı (site yapısı değişmiş olabilir).")
        VMClub._token, VMClub._token_time = m.group(1), time.time()
        return VMClub._token

    async def search(self, query: str) -> list[Offer]:
        token = await self._csrf()
        headers = {
            "X-CSRF-TOKEN": token,
            "X-Requested-With": "XMLHttpRequest",
            "Referer": BASE + "/",
            "Accept": "application/json",
        }
        data = {"q": query, "field": "fast-search"}
        r = await self.client.post(BASE + "/products/fast-search", data=data, headers=headers)
        if r.status_code == 419:          # jeton süresi dolmuş -> yenile
            VMClub._token = None
            headers["X-CSRF-TOKEN"] = await self._csrf()
            r = await self.client.post(BASE + "/products/fast-search", data=data, headers=headers)
        self._check(r)
        items = r.json().get("items", [])

        offers = []
        for it in items:
            name = it.get("name") or it.get("admin_name") or ""
            price = to_float(it.get("price"))
            loy = it.get("loyaltyDiscounts") or {}
            card = to_float(loy.get("offerPriceIbclVAT"))
            if card is not None and price is not None and card >= price:
                card = None
            offers.append(Offer(
                store=self.id, store_name=self.name, name=name, price=price,
                url=it.get("link") or BASE,
                card_price=card,
                card_label="VM Club kartı ile" if card else "",
                image=it.get("get_icon") or "",
                volume_l=parse_volume(name),
                promo_text=(f"Kart indirimi -{loy.get('discountAmount')} €" if card else ""),
                currency=it.get("currency") or "EUR",
            ))
        return offers

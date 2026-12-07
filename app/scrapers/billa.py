"""Billa (billa.bg): Billa'nın online mağazası yok. Billa'nın kendi sitesinden
bağlantı verilen görme engelliler için metin broşürü (ssbbilla.site) okunur:
haftalık broşür, gelecek haftanın broşürü ve özel kataloglar.

Tüm kataloglar bir kez indirilip bellekte tutulur (cache_ttl), aramalar yerel
olarak yapılır.
"""
from __future__ import annotations

import asyncio
import re
import time

from bs4 import BeautifulSoup

from ..matching import match, parse_query, parse_volume
from ..models import Offer
from .base import Scraper, parse_price

SSB = "https://ssbbilla.site"


def _txt(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


class Billa(Scraper):
    id = "billa"
    name = "Billa"
    color = "#ffd200"
    homepage = "https://www.billa.bg/promocii/sedmichna-broshura"
    cache_ttl = 3 * 3600

    _catalog: list[Offer] = []
    _catalog_time: float = 0
    _lock = asyncio.Lock()

    async def _load_catalogs(self) -> list[Offer]:
        async with Billa._lock:
            if Billa._catalog and time.time() - Billa._catalog_time < self.cache_ttl:
                return Billa._catalog
            r = await self.get(SSB + "/")
            links = sorted(set(re.findall(r'href="(https://ssbbilla\.site/catalog/[^"]+)"', r.text)))
            pages = await asyncio.gather(*(self.client.get(u) for u in links), return_exceptions=True)
            offers: list[Offer] = []
            for url, resp in zip(links, pages):
                if isinstance(resp, Exception) or resp.status_code != 200:
                    continue
                offers.extend(self._parse_catalog(url, resp.text))
            Billa._catalog, Billa._catalog_time = offers, time.time()
            return offers

    def _parse_catalog(self, url: str, html: str) -> list[Offer]:
        soup = BeautifulSoup(html, "html.parser")
        title = _txt(soup.select_one("title")).split("|")[0].strip()
        valid = ""
        out = []
        for prod in soup.select("div.productSection > div.product"):
            cells = prod.find_all("div", recursive=False)
            if len(cells) < 6:
                continue
            text = _txt(cells[0])
            if not valid:
                m = re.search(r"(?:Валидност:\s*)?от [^.]*?(\d{2}\.\d{2}\.)\s*до [^.]*?(\d{2}\.\d{2}\.\d{4})", text)
                if m:
                    valid = f"{m.group(1)} - {m.group(2)}"
            first_prices = [parse_price(_txt(s)) for s in cells[2].select("span.price")]
            last_prices = [parse_price(_txt(s)) for s in cells[5].select("span.price")]
            final = next((p for p in last_prices if p), None)
            if final is None:
                continue
            col3 = first_prices[0] if first_prices else None   # eski / normal fiyat
            prefix, _, rest = text.partition(" - ")
            low = prefix.lower()
            is_card = "billa card" in low
            is_app = "billa app" in low
            name = rest if prefix and rest and len(prefix) < 40 else text

            price, old, card, label = final, None, None, ""
            if is_card or is_app:
                card = final
                price = col3          # kartsız fiyat (bazen bilinmiyor -> None)
                label = "Billa Card ile" if is_card else "Billa App ile"
            elif col3 and col3 > final:
                old = col3
            promo = prefix if prefix and rest and len(prefix) < 40 else ""
            m = re.search(r"Кешбек в Billa Card - ([\d,\.]+)\s*€", text)
            if m:
                promo = f"Billa Card ile {m.group(1)} € geri ödeme (cashback)"
            out.append(Offer(
                store=self.id, store_name=self.name, name=name,
                price=price, old_price=old, card_price=card, card_label=label,
                url=url, volume_l=parse_volume(name),
                promo_text=(f"{title}: {promo}" if promo else title),
                valid_text=valid,
            ))
        return out

    async def search(self, query: str) -> list[Offer]:
        catalog = await self._load_catalogs()
        q = parse_query(query)
        return [o for o in catalog if match(q, o.name, o.volume_l).ok]

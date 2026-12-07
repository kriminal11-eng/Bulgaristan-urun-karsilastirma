"""Metro (shop.metro.bg): Metro online mağazasının arama + fiyat API'leri.

Metro fiyatları KDV'siz gösterir; burada her zaman KDV DAHİL (brüt) fiyat
kullanılır. "Вземи повече, спести повече" kademeli fiyatları (2 adet, 3
adet ...) çoklu alım olarak eklenir.
"""
from __future__ import annotations

import os

from ..models import MultiBuy, Offer
from .base import Scraper, to_float

BASE = "https://shop.metro.bg"
# Fiyatlar mağazaya göre değişebilir. 00010 = varsayılan (Sofya). Değiştirmek
# için METRO_STORE_ID ortam değişkenini ayarlayın (00010-00016, 00020-00022, 00025, 00042).
STORE_ID = os.environ.get("METRO_STORE_ID", "00010")


class Metro(Scraper):
    id = "metro"
    name = "Metro"
    color = "#003d7c"
    homepage = BASE + "/shop"

    async def search(self, query: str) -> list[Offer]:
        params = {
            "storeId": STORE_ID, "language": "bg-BG", "country": "BG",
            "query": query, "rows": "40", "page": "1",
        }
        r = await self.get(BASE + "/searchdiscover/articlesearch/search", params=params)
        ids = r.json().get("resultIds") or []
        if not ids:
            return []

        detail_params = [("storeIds", STORE_ID), ("country", "BG"), ("locale", "bg-BG"),
                         ("details", "true")] + [("ids", i) for i in ids]
        r = await self.get(BASE + "/evaluate.article.v1/betty-variants", params=detail_params)
        result = r.json().get("result") or {}

        offers = []
        for art_no, art in result.items():
            for var_no, var in (art.get("variants") or {}).items():
                for bun_no, bun in (var.get("bundles") or {}).items():
                    st = (bun.get("stores") or {}).get(STORE_ID) or {}
                    sp = st.get("sellingPriceInfo") or {}
                    price = to_float(sp.get("finalPrice") or sp.get("grossPrice"))
                    if price is None:
                        continue
                    old = to_float(sp.get("grossStrikeThrough"))
                    if old is not None and old <= price:
                        old = None

                    multi = []
                    sdnr = sp.get("summaryDnrInfo") or {}
                    for lvl, info in sorted((sdnr.get("levels") or {}).items(),
                                            key=lambda kv: float(kv[0])):
                        try:
                            qty = int(float(lvl))
                        except ValueError:
                            continue
                        up = to_float(info.get("finalSingleGrossPrice"))
                        if qty >= 2 and up and up < price:
                            multi.append(MultiBuy(qty=qty, unit_price=up,
                                                  label=f"{qty}+ adet alımda"))

                    vol = None
                    content = bun.get("contentData") or {}
                    ncv = content.get("netContentVolume") or {}
                    if ncv.get("value"):
                        u = (ncv.get("uom") or "").upper()
                        v = float(ncv["value"])
                        vol = v / 1000 if u == "ML" else (v / 100 if u == "CL" else v)

                    labels = [x.get("translatedLabel") for x in (sp.get("promotionLabels") or {}).values()
                              if x.get("translatedLabel")]
                    end = ((sp.get("appliedPromotionInfo") or {}).get("endTime") or "")[:10]
                    name = bun.get("description") or var.get("description") or art_no
                    size = bun.get("bundleSize")
                    try:
                        n_pack = int(float(size or 1))
                    except ValueError:
                        n_pack = 1
                    if n_pack > 1:
                        name += f" (x{n_pack} paket fiyatı)"
                        if vol:
                            vol *= n_pack   # fiyat paketin tamamı için
                    offers.append(Offer(
                        store=self.id, store_name=self.name, name=name,
                        price=price, old_price=old, multi_buy=multi,
                        url=f"{BASE}/shop/pv/{art_no}/{var_no}/{bun_no}",
                        image=var.get("imageUrlL") or var.get("imageUrl") or "",
                        volume_l=round(vol, 3) if vol else None,
                        promo_text=", ".join(labels),
                        valid_text=f"{end} tarihine kadar" if end and old else "",
                    ))
        return offers

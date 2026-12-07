"""Ortak veri modeli: her mağazadan gelen ürün teklifi."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class MultiBuy:
    """Çoklu alım indirimi: `qty` adet alındığında adet başı fiyat."""
    qty: int
    unit_price: float
    label: str = ""


@dataclass
class Offer:
    store: str                      # mağaza kimliği (ör. "vmclub")
    store_name: str                 # görünen ad (ör. "VM Club")
    name: str                       # ürün adı
    price: Optional[float]          # normal (kartsız, tek adet) fiyat, EUR
    url: str                        # ürün / kampanya sayfası
    old_price: Optional[float] = None       # üstü çizili eski fiyat
    card_price: Optional[float] = None      # sadakat kartı fiyatı
    card_label: str = ""                    # ör. "VM Club kartı ile"
    multi_buy: list[MultiBuy] = field(default_factory=list)
    image: str = ""
    volume_l: Optional[float] = None        # litre cinsinden hacim (varsa)
    promo_text: str = ""                    # kampanya açıklaması
    valid_text: str = ""                    # geçerlilik ("07.12 - 13.12")
    currency: str = "EUR"

    @property
    def best_price(self) -> Optional[float]:
        """Kart ve çoklu alım dahil ulaşılabilecek en düşük adet fiyatı."""
        cands = [p for p in [self.price, self.card_price] if p]
        cands += [m.unit_price for m in self.multi_buy if m.unit_price]
        return round(min(cands), 2) if cands else None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["best_price"] = self.best_price
        bp = self.best_price
        d["per_liter"] = round(bp / self.volume_l, 2) if bp and self.volume_l else None
        return d

    @staticmethod
    def from_dict(d: dict) -> "Offer":
        d = dict(d)
        d.pop("best_price", None)
        d.pop("per_liter", None)
        d["multi_buy"] = [MultiBuy(**m) for m in d.get("multi_buy") or []]
        return Offer(**d)

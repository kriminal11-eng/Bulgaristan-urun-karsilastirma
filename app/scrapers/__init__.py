"""Mağaza kaydı. Yeni bir kodlu adaptör eklediğinizde BUILTIN listesine ekleyin."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import httpx

from .base import Scraper
from .billa import Billa
from .drinklink import DrinkLink
from .generic import GENERIC_TYPES
from .kaufland import Kaufland
from .lidl import Lidl
from .metro import Metro
from .vmclub import VMClub

BUILTIN: list[type[Scraper]] = [VMClub, Metro, DrinkLink, Lidl, Kaufland, Billa]

SITES_FILE = Path(__file__).resolve().parents[2] / "sites.json"
log = logging.getLogger(__name__)


def build_scrapers(client: httpx.AsyncClient) -> list[Scraper]:
    scrapers: list[Scraper] = [cls(client) for cls in BUILTIN]
    disabled: set[str] = set()
    if SITES_FILE.exists():
        try:
            cfg = json.loads(SITES_FILE.read_text(encoding="utf-8"))
        except ValueError as e:
            log.error("sites.json okunamadı: %s", e)
            cfg = {}
        disabled = set(cfg.get("disabled") or [])
        for site in cfg.get("sites") or []:
            typ = GENERIC_TYPES.get(site.get("type", ""))
            if not typ:
                log.error("sites.json: bilinmeyen tip %r (%s)", site.get("type"), site.get("id"))
                continue
            scrapers.append(typ(client, site))
    return [s for s in scrapers if s.id not in disabled]

"""Arama sorgusunu ayrıştırma ve ürün adlarıyla eşleştirme.

- Kiril harfleri Latin'e çevrilir (Чивас -> chivas), böylece Latin yazılmış
  bir sorgu Bulgarca ürün adlarıyla da eşleşir.
- Hacim (1 lt, 0.7l, 700 ml, 1л ...) ve yaş (12 yo, 12-годишно ...) ayrıca
  ayrıştırılır ve karşılaştırılır.
- "viski / whisky / уиски" gibi kategori kelimeleri isteğe bağlıdır: ürün
  adında geçmeseler de ürün eşleşir (Metro gibi siteler adı yazmıyor).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n",
    "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y",
    "ю": "yu", "я": "ya", "ѝ": "i",
}
_TR = {"ş": "s", "ı": "i", "ğ": "g", "ü": "u", "ö": "o", "ç": "c", "â": "a", "î": "i"}

# Kategori eş anlamlıları (Türkçe / İngilizce / Bulgarca-transliterasyon).
# İlk eleman Bulgarca arama terimi, ikincisi normalize edilmiş anahtar.
CATEGORY_GROUPS: list[tuple[str, str, set[str]]] = [
    ("уиски", "whisky", {"viski", "whisky", "whiskey", "uiski", "uisky", "wisky", "skoch", "scotch"}),
    ("водка", "vodka", {"votka", "vodka"}),
    ("джин", "gin", {"cin", "gin", "dzhin"}),
    ("ром", "rum", {"rom", "rum"}),
    ("коняк", "cognac", {"konyak", "cognac", "kanyak", "brandi", "brandy", "brendi"}),
    ("текила", "tequila", {"tekila", "tequila"}),
    ("ликьор", "liqueur", {"likor", "liqueur", "likyor"}),
    ("ракия", "rakia", {"rakia", "rakiya", "raki"}),
    ("бира", "beer", {"bira", "beer"}),
    ("вино", "wine", {"sarap", "wine", "vino"}),
    ("шампанско", "champagne", {"sampanya", "champagne", "shampansko"}),
]
_CAT_LOOKUP = {w: key for _, key, ws in CATEGORY_GROUPS for w in ws}
_CAT_BG = {key: bg for bg, key, _ in CATEGORY_GROUPS}

_VOL_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(ml|мл|cl|кл|lt|ltr|litre|liter|litr|l|л|литра|литър)(?![a-zа-я])",
    re.I,
)
_AGE_RE = re.compile(
    r"(\d{1,2})\s*[- ]?\s*(yo|y\.o\.?|y|years?|yrs?|yil(?:lik)?|yaş|yas|годишно|годишен|год\.?|г\.(?=\s))(?![a-zа-я])",
    re.I,
)
# Birimsiz ondalık sayı (0.7, 1,5) -> litre kabul edilir.
_BARE_VOL_RE = re.compile(r"(?<![\d.,])(\d[.,]\d{1,3})(?![\d.,%])")
# "6 x 0,33 л", "2 бр х 1,5 л" gibi çoklu paketler.
_PACK_RE = re.compile(r"(\d{1,3})\s*(?:бр\.?|pcs|adet)?\s*[xх×]\s*(?=\d)", re.I)
_STOP = {"ve", "and", "ile", "the", "за", "и", "с", "от", "na", "of"}
# Ürün adında olmasa da eşleşmeyi bozmayan zayıf kelimeler.
_WEAK = {"label", "edition", "blended", "blend", "original", "classic", "the",
         "bottle", "sise", "litre", "liter", "lt", "ml"}
# Sitelere gönderilecek sorguda en fazla bu kadar kelime (geniş arama + yerel filtre).
SITE_QUERY_WORDS = 2


def translit(s: str) -> str:
    s = s.lower()
    out = []
    for ch in s:
        out.append(_CYR.get(ch) or _TR.get(ch) or ch)
    s = "".join(out)
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def parse_volume(text: str, bare: bool = False) -> Optional[float]:
    """Metindeki ilk hacmi litre olarak döndürür. "6 x 0,33 л" -> 1.98 (toplam).

    bare=True ise birimsiz ondalık sayıları da (sorgudaki "0.7") litre sayar.
    """
    low = text.lower()
    m = _VOL_RE.search(low)
    if not m:
        if bare:
            b = _BARE_VOL_RE.search(low)
            if b:
                v = float(b.group(1).replace(",", "."))
                return v if 0 < v <= 5 else None
        return None
    val = float(m.group(1).replace(",", "."))
    pack = None
    for pm in _PACK_RE.finditer(low[: m.end()]):
        if pm.end() == m.start():
            pack = int(pm.group(1))
    unit = m.group(2).lower()
    if unit in ("ml", "мл"):
        val /= 1000
    elif unit in ("cl", "кл"):
        val /= 100
    if val <= 0 or val > 30:
        return None
    if pack and 1 < pack <= 48:
        val *= pack
    return round(val, 3)


def parse_age(text: str) -> Optional[int]:
    m = _AGE_RE.search(text.lower())
    return int(m.group(1)) if m else None


def _tokens(text: str) -> list[str]:
    t = translit(text)
    t = t.replace("'", "").replace("’", "").replace("`", "")
    return [w for w in re.split(r"[^a-z0-9]+", t) if w]


@dataclass
class Query:
    raw: str
    keywords: list[str] = field(default_factory=list)   # zorunlu kelimeler
    categories: list[str] = field(default_factory=list)  # isteğe bağlı
    volume_l: Optional[float] = None
    age: Optional[int] = None
    site_query: str = ""          # mağaza sitelerine gönderilecek sorgu

    def to_dict(self) -> dict:
        return {
            "raw": self.raw, "keywords": self.keywords, "categories": self.categories,
            "volume_l": self.volume_l, "age": self.age, "site_query": self.site_query,
        }


def parse_query(raw: str) -> Query:
    q = Query(raw=raw.strip())
    text = q.raw
    q.volume_l = parse_volume(text, bare=True)
    q.age = parse_age(text)
    stripped = _VOL_RE.sub(" ", text)
    stripped = _AGE_RE.sub(" ", stripped)
    stripped = _BARE_VOL_RE.sub(" ", stripped)

    site_words = []
    for word in stripped.split():
        toks = _tokens(word)
        if not toks:
            continue
        cat = None
        for t in toks:
            if t in _CAT_LOOKUP:
                cat = _CAT_LOOKUP[t]
        if cat:
            q.categories.append(cat)
            continue
        for t in toks:
            if t in _STOP or t in _WEAK or (len(t) < 2 and not t.isdigit()):
                continue
            q.keywords.append(t)
        if not any(t in _WEAK or t in _STOP for t in toks):
            site_words.append(word)

    if site_words:
        # Sitelere sadece ilk kelimeler (genelde marka) gönderilir; ayrıntı
        # (çeşit, yaş, hacim) yerelde filtrelenir. Siteler uzun sorgularda
        # çoğu zaman hiç sonuç döndürmüyor.
        q.site_query = " ".join(site_words[:SITE_QUERY_WORDS])
    elif q.categories:   # sadece "viski" gibi bir şey arandıysa Bulgarcasını gönder
        q.site_query = " ".join(_CAT_BG[c] for c in q.categories)
    else:
        q.site_query = q.raw
    return q


def _token_present(tok: str, prod_tokens: list[str], prod_joined: str) -> bool:
    if tok in prod_tokens:
        return True
    if tok.isdigit():
        return False
    if len(tok) >= 4 and tok in prod_joined:
        return True
    # transliterasyon farkları için bulanık karşılaştırma (jameson ~ dzheymsan değil ama
    # whiskey ~ whisky, daniels ~ danielss vb.)
    for p in prod_tokens:
        if len(p) >= 4 and SequenceMatcher(None, tok, p).ratio() >= 0.8:
            return True
    return False


@dataclass
class MatchResult:
    ok: bool
    volume_match: Optional[bool]   # None: ürün hacmi bilinmiyor / sorguda hacim yok
    age_match: Optional[bool]


def match(q: Query, product_name: str, product_volume: Optional[float]) -> MatchResult:
    prod_tokens = _tokens(product_name)
    # 12-годишно / 12YO / 12 yo -> hepsi aynı yaşa normalize edilir
    prod_age = parse_age(product_name)
    if prod_age is None:
        m = re.search(r"\b(\d{1,2})\s*yo\b", " ".join(prod_tokens))
        if m:
            prod_age = int(m.group(1))
    joined = " ".join(prod_tokens)

    ok = all(_token_present(k, prod_tokens, joined) for k in q.keywords)
    if not q.keywords and q.categories:
        ok = any(any(_CAT_LOOKUP.get(t) == c for t in prod_tokens) for c in q.categories)

    age_match = None
    if q.age is not None and prod_age is not None:
        # ürün adında başka bir yaş yazıyorsa ele; hiç yaş yazmıyorsa tut (işaretlenir)
        age_match = prod_age == q.age
        if not age_match:
            ok = False

    volume_match = None
    if q.volume_l is not None and product_volume is not None:
        volume_match = abs(product_volume - q.volume_l) < 0.011
    return MatchResult(ok=ok, volume_match=volume_match, age_match=age_match)

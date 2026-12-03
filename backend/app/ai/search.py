"""Natural-language auction search: deterministic query parsing + local embeddings.

No external LLM. The parser extracts structured filters (price, time, status,
category) with explicit rules; the remaining words are embedded locally with
all-MiniLM-L6-v2 (fastembed / ONNX Runtime) and matched against public listing
text with pgvector. If the model cannot load, callers fall back to Postgres
full-text search.
"""

import hashlib
import logging
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger("app.search")
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
IST = timezone(timedelta(hours=5, minutes=30))

CATEGORY_WORDS = {
    "Cameras": r"cameras?|photograph\w*|lens(?:es)?|rangefinders?",
    "Textiles": r"textiles?|sarees?|saris?|fabrics?|handloom\w*|silk|weav\w*|shawls?|rugs?|carpets?|quilts?",
    "Collectibles": r"collectibles?|collectable|memorabilia|coins?|stamps?|figurines?",
    "Antiques": r"antiques?|antiquit\w*",
    "Books": r"books?|novels?|first editions?|manuscripts?|atlas(?:es)?",
    "Art": r"art|arts|artworks?|paintings?|prints?|watercolou?rs?|sculptures?",
    "Electronics": r"electronics?|gadgets?|phones?|laptops?|computers?|radios?|consoles?",
    "Tech Accessories": r"tech accessor\w*|accessor(?:y|ies)|keyboards?|headphones?|mice|mouse|chargers?|speakers?",
    "Furniture": r"furniture|desks?|chairs?|tables?|cabinets?|stools?|shelv\w*",
    "Jewellery": r"jewell?e?ry|rings?|necklaces?|bracelets?|earrings?|pendants?|bangles?",
    "Watches": r"watch(?:es)?|clocks?|timepieces?",
    "Fashion": r"fashion|cloth(?:ing|es)|dress(?:es)?|bags?|shoes?|jackets?",
    "Musical Instruments": r"musical instruments?|instruments?|guitars?|violins?|sitars?|pianos?|drums?|flutes?|tablas?|harmoniums?",
    "Sports": r"sports?|sporting|cricket|bats?|rackets?|racquets?|bicycles?|footballs?",
    "Home Decor": r"home decor|d[eé]cor|lamps?|vases?|mirrors?|candle\w*",
    "Handcrafted": r"handcraft\w*|handicrafts?|crafts?|artisan\w*",
    "Vintage": r"vintage (?:products?|items?|goods|finds?)|retro (?:products?|items?)",
}
STATUS_PHRASES = [
    (r"\b(currently )?(available|open) (for|to) bid(ding)?\b|\blive\b|\bopen now\b|\baccepting bids\b|\bbiddable\b", "live"),
    (r"\bupcoming\b|\bstarting soon\b|\bnot (yet )?started\b|\bscheduled\b|\bopening soon\b", "scheduled"),
    (r"\b(closed|ended|finished|past|sold)\b", "closed"),
]
STOPWORDS = set("""find show me get search look looking for some any all the a an of and or with items item auctions auction lots lot
please that which are is to in on at listings listing currently available bidding""".split())
MONEY = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|lac)?\b"


def _money(number: str, suffix: str | None) -> int:
    value = float(number.replace(",", ""))
    mult = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5}.get((suffix or "").lower(), 1)
    return int(round(value * mult * 100))  # paise


@dataclass
class ParsedQuery:
    raw: str
    text: str
    min_price: int | None = None
    max_price: int | None = None
    ending_before: datetime | None = None
    statuses: tuple[str, ...] = ("live", "scheduled")
    categories: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def parse_query(raw: str, now: datetime | None = None) -> ParsedQuery:
    now = now or datetime.now(timezone.utc)
    q = " " + " ".join(raw.lower().split())[:300] + " "
    out = ParsedQuery(raw=raw.strip()[:300], text="")

    def cut(match: re.Match) -> None:
        nonlocal q
        q = q[: match.start()] + " " + q[match.end():]

    if m := re.search(rf"\bbetween\s+{MONEY}\s*(?:and|to|-)\s*{MONEY}", q):
        out.min_price, out.max_price = sorted((_money(m[1], m[2]), _money(m[3], m[4])))
        cut(m)
    if m := re.search(rf"\b(?:under|below|less than|cheaper than|up ?to|max(?:imum)?|within|at most)\s+{MONEY}", q):
        out.max_price = _money(m[1], m[2])
        cut(m)
    if m := re.search(rf"\b(?:over|above|more than|at least|min(?:imum)?|starting (?:at|from))\s+{MONEY}", q):
        out.min_price = _money(m[1], m[2])
        cut(m)

    local = now.astimezone(IST)
    end_of_day = local.replace(hour=23, minute=59, second=59, microsecond=0)
    for pattern, deadline, label in (
        (r"\b(?:ending|closing|ends|closes)?\s*today\b", end_of_day, "ending today"),
        (r"\b(?:ending|closing|ends|closes)\s+tomorrow\b", end_of_day + timedelta(days=1), "ending tomorrow"),
        (r"\b(?:ending|closing|ends|closes)?\s*this week\b", end_of_day + timedelta(days=6 - local.weekday()), "ending this week"),
        (r"\b(?:ending|closing)\s+soon\b|\blast chance\b", local + timedelta(hours=24), "ending within 24 hours"),
        (r"\b(?:ending|closing|ends|closes)?\s*this month\b",
         (local.replace(day=28) + timedelta(days=4)).replace(day=1, hour=0, minute=0, second=0) - timedelta(seconds=1), "ending this month"),
    ):
        if m := re.search(pattern, q):
            out.ending_before = deadline.astimezone(timezone.utc)
            out.notes.append(label)
            cut(m)
            break

    for pattern, status in STATUS_PHRASES:
        if m := re.search(pattern, q):
            out.statuses = (status,)
            cut(m)
            break
    if out.ending_before and out.statuses == ("live", "scheduled"):
        out.statuses = ("live",)  # "ending ..." implies bidding is open

    for category, words in CATEGORY_WORDS.items():
        if re.search(rf"\b(?:{words})\b", q):
            out.categories.append(category)

    words = [w for w in re.findall(r"[a-z0-9]+", q) if w not in STOPWORDS and not w.isdigit()]
    out.text = " ".join(words) or " ".join(out.categories).lower()
    return out


def listing_text(title: str, category: str | None, condition: str | None, description: str | None) -> str:
    return f"{title}. Category: {category or ''}. Condition: {condition or ''}. {description or ''}"[:2000]


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Embedder:
    """Lazy, thread-safe, failure-tolerant wrapper around the local embedding model."""

    def __init__(self, cache_dir: Path, enabled: bool = True):
        self._cache_dir, self._enabled = cache_dir, enabled
        self._model = None
        self._failed = False
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return self._enabled and not self._failed

    def _load(self):
        with self._lock:
            if self._model is None and self.available:
                try:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(MODEL_NAME, cache_dir=str(self._cache_dir))
                except Exception:
                    logger.exception("Embedding model unavailable; search falls back to keywords")
                    self._failed = True
        return self._model

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        model = self._load()
        if model is None:
            return None
        return [[float(x) for x in v] for v in model.embed(texts)]


def to_pgvector(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"

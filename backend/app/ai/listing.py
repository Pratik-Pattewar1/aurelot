"""AI Listing Studio: photo -> editable listing draft (never auto-saved or published).

Only the sanitised photo and a fixed prompt are sent to Gemini. No user, bidder
or bid data is involved. When Gemini is unavailable, a deterministic template
plus locally computed image facts are returned instead.
"""

import time
from collections.abc import Hashable
from collections import defaultdict, deque
from io import BytesIO
from typing import Literal
from uuid import UUID

from PIL import Image
from pydantic import BaseModel, Field

from app.ai.gemini import AIUnavailable, GeminiService
from app.core.errors import AppError

CATEGORIES = ("Antiques", "Art", "Books", "Cameras", "Collectibles", "Electronics", "Fashion", "Furniture",
              "Handcrafted", "Home Decor", "Jewellery", "Musical Instruments", "Sports", "Tech Accessories",
              "Textiles", "Vintage", "Watches", "Other")
CONDITIONS = ("New", "Used - Excellent", "Used - Good", "Used - Fair", "Restored", "For parts", "Unknown")
Confidence = Literal["high", "medium", "low"]

PROMPT = """You are helping a charity silent-auction administrator draft a listing from ONE photo.
Rules (follow strictly):
- Describe ONLY what is visible in the photo. Do not invent brand, model, year, materials,
  dimensions, provenance, authenticity or specifications unless clearly readable (e.g. a visible logo or label).
- If identification is uncertain, say so in uncertainty_notes and use cautious wording
  ("appears to be", "possibly"). Use identification_confidence = low/medium/high honestly.
- Never estimate or mention prices or value.
- If people appear, do not identify them or describe personal characteristics.
- If the photo does not show a sellable item, set is_sellable_item=false and explain in uncertainty_notes.
- title: concise and factual, max 120 characters.
- description: 2-4 short paragraphs a bidder would find useful; end with a sentence noting
  details should be verified in person. Plain text, no markdown.
- category: one of the allowed values; condition: one of the allowed values, "Unknown" if not visible.
- tags: 3-8 lowercase search keywords. attributes: visible properties (e.g. colour, material if obvious,
  visible text) with a confidence for each.
"""


class ListingAttribute(BaseModel):
    name: str
    value: str
    confidence: Confidence


class ListingDraftAI(BaseModel):
    """Exactly what Gemini must return (schema-constrained)."""

    is_sellable_item: bool
    title: str
    description: str
    category: Literal[CATEGORIES]  # type: ignore[valid-type]
    condition: Literal[CONDITIONS]  # type: ignore[valid-type]
    tags: list[str]
    attributes: list[ListingAttribute]
    identification_confidence: Confidence
    uncertainty_notes: str


class ImageFacts(BaseModel):
    width: int
    height: int
    orientation: Literal["landscape", "portrait", "square"]
    dominant_colours: list[str]


class ListingSuggestion(BaseModel):
    source: Literal["gemini", "template"]
    model: str | None = None
    cached: bool = False
    fallback_reason: str | None = None
    title: str
    description: str
    category: str | None
    item_condition: str | None
    tags: list[str]
    attributes: list[ListingAttribute]
    identification_confidence: Confidence | None
    uncertainty_notes: str
    is_sellable_item: bool = True
    image_facts: ImageFacts


# --------------------------------------------------------------------- local --
_PALETTE = {
    "black": (20, 20, 20), "white": (240, 240, 240), "grey": (128, 128, 128), "silver": (192, 192, 192),
    "red": (200, 30, 30), "maroon": (110, 20, 30), "orange": (235, 130, 30), "gold": (212, 175, 55),
    "yellow": (240, 220, 50), "olive": (110, 110, 40), "green": (40, 150, 60), "teal": (30, 130, 130),
    "blue": (40, 80, 200), "navy": (20, 30, 90), "purple": (120, 50, 160), "pink": (230, 130, 170),
    "brown": (120, 75, 40), "beige": (225, 205, 170),
}


def _name_colour(rgb: tuple[int, int, int]) -> str:
    return min(_PALETTE, key=lambda n: sum((a - b) ** 2 for a, b in zip(rgb, _PALETTE[n], strict=True)))


def image_facts(webp: bytes) -> ImageFacts:
    with Image.open(BytesIO(webp)) as img:
        w, h = img.size
        small = img.convert("RGB").resize((64, 64))
        q = small.quantize(colors=4, method=Image.Quantize.MEDIANCUT)
        palette = q.getpalette() or []
        counts = sorted(q.getcolors() or [], reverse=True)
    names: list[str] = []
    for _, idx in counts:
        name = _name_colour(tuple(palette[idx * 3: idx * 3 + 3]))  # type: ignore[arg-type]
        if name not in names:
            names.append(name)
    ratio = w / h
    orientation = "square" if 0.9 <= ratio <= 1.1 else "landscape" if ratio > 1 else "portrait"
    return ImageFacts(width=w, height=h, orientation=orientation, dominant_colours=names[:3])


def for_model(webp: bytes, max_edge: int = 768) -> bytes:
    """Smaller copy for the AI request (cost/latency); already EXIF-free WebP."""
    with Image.open(BytesIO(webp)) as img:
        img = img.convert("RGB")
        img.thumbnail((max_edge, max_edge))
        out = BytesIO()
        img.save(out, "WEBP", quality=80)
        return out.getvalue()


def template_suggestion(facts: ImageFacts, reason: str) -> ListingSuggestion:
    colours = ", ".join(facts.dominant_colours) or "not determined"
    description = (
        "[What the item is, in one sentence]\n\n"
        "Condition: [describe wear, marks or repairs]\n"
        "Size / dimensions: [measure before publishing]\n"
        "Notable details: [maker's marks, materials, what is included]\n\n"
        f"Photo notes (automatic): {facts.orientation} photo, {facts.width}x{facts.height}px, "
        f"main colours {colours}.\n\nPlease verify all details in person before publishing."
    )
    return ListingSuggestion(
        source="template", fallback_reason=reason, title="", description=description,
        category=None, item_condition=None, tags=[], attributes=[
            ListingAttribute(name="Main colours", value=colours, confidence="medium")],
        identification_confidence=None,
        uncertainty_notes="AI suggestions are unavailable right now; a template was provided instead.",
        image_facts=facts,
    )


def _normalise(ai: ListingDraftAI, facts: ImageFacts, model: str, cached: bool) -> ListingSuggestion:
    tags = list(dict.fromkeys(t.strip().lower()[:30] for t in ai.tags if t.strip()))[:8]
    title = " ".join(ai.title.split())[:140]
    return ListingSuggestion(
        source="gemini", model=model, cached=cached,
        title=title if len(title) >= 3 else "", description=ai.description.strip()[:5000],
        category=ai.category, item_condition=None if ai.condition == "Unknown" else ai.condition,
        tags=tags, attributes=ai.attributes[:12],
        identification_confidence=ai.identification_confidence,
        uncertainty_notes=ai.uncertainty_notes.strip()[:600], is_sellable_item=ai.is_sellable_item,
        image_facts=facts,
    )


# ------------------------------------------------------------- rate limiting --
class RateLimiter:
    """Sliding-window limiter keyed by user ID (AI) or client IP (public search)."""

    def __init__(self, limit: int, per_seconds: float,
                 message: str = "Too many AI requests. Please wait a minute.", code: str = "ai_rate_limited"):
        self.limit, self.window, self.message, self.code = limit, per_seconds, message, code
        self._hits: dict[Hashable, deque[float]] = defaultdict(deque)

    def check(self, key: Hashable) -> None:
        now = time.monotonic()
        if len(self._hits) > 10_000:  # bound memory on public endpoints: drop idle keys
            for k in [k for k, h in self._hits.items() if not h or now - h[-1] > self.window]:
                del self._hits[k]
        hits = self._hits[key]
        while hits and now - hits[0] > self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            raise AppError(self.message, code=self.code, status_code=429)
        hits.append(now)


async def suggest_listing(ai: GeminiService, sanitized_webp: bytes) -> ListingSuggestion:
    facts = image_facts(sanitized_webp)
    try:
        result = await ai.generate_json(task="listing_studio.v1", schema=ListingDraftAI, prompt=PROMPT,
                                        image=for_model(sanitized_webp), image_mime="image/webp")
    except AIUnavailable as exc:
        return template_suggestion(facts, exc.reason)
    return _normalise(result.data, facts, result.model, result.cached)

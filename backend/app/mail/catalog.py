"""What each AURELOT transactional email says (Phase C).

One builder per template in public.email_templates_map. A builder receives ONLY the
template's allow-listed params (migration 022) and returns plain text pieces; the HTML
and plain-text layouts in app/mail/templates add the brand frame and escape everything.

Privacy rules every builder follows:
  * no bid amount anywhere, including the winner's email: results live behind sign-in;
  * no other bidder, no bid counts while bidding is open, no reserve price;
  * the auction title is the only free text, and it is public.
Registration and password-reset emails are NOT here: Supabase Auth sends them.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

IST = timezone(timedelta(hours=5, minutes=30), "IST")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


@dataclass(frozen=True)
class EmailContent:
    subject: str
    heading: str
    paragraphs: list[str]
    cta_label: str | None = None
    cta_path: str | None = None
    preheader: str = ""
    notes: list[str] = field(default_factory=list)


def clean(value: object, limit: int = 140) -> str:
    """Single-line, control-free text (blocks header injection in subjects)."""
    return _CONTROL.sub(" ", str(value or "")).strip()[:limit]


def _title(p: dict) -> str:
    return clean(p.get("title")) or "an auction"


def _auction_path(p: dict) -> str | None:
    aid = clean(p.get("auction_id"), 64)
    return f"/auctions/{quote(aid, safe='')}" if aid else None


def _admin_path(p: dict) -> str | None:
    aid = clean(p.get("auction_id"), 64)
    return f"/admin/auctions/{quote(aid, safe='')}" if aid else None


def format_time(value: object) -> str | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    local = moment.astimezone(IST)
    hour = local.strftime("%I").lstrip("0") or "12"
    return f"{local.day} {local:%b %Y}, {hour}:{local:%M} {local:%p}".replace("AM", "am").replace("PM", "pm") + " IST"


def _int(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


SEALED_NOTE = "For your security, AURELOT emails never contain bid amounts."

# ---------------------------------------------------------------------------
# The bidder's own bid actions (optional: bid receipts)
# ---------------------------------------------------------------------------
def bid_submitted(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Sealed bid received: {t}", heading="Your sealed bid is in",
        preheader="Your bid is encrypted and stays sealed until the auction closes.",
        paragraphs=[f"We received your sealed bid on “{t}”. It is encrypted and stays sealed until the "
                    "auction closes: nobody, including the AURELOT team, can see it before then.",
                    "You can revise or withdraw it from the auction page while bidding is open."],
        cta_label="View auction", cta_path=_auction_path(p), notes=[SEALED_NOTE])


def bid_resubmitted(p: dict) -> EmailContent:
    t, rev = _title(p), _int(p.get("revision"))
    return EmailContent(
        subject=f"Sealed bid re-submitted: {t}", heading="Your new sealed bid is in",
        preheader="Your new bid replaces the one you withdrew.",
        paragraphs=[f"You submitted a new sealed bid on “{t}”" + (f" (revision {rev})" if rev else "") +
                    ". It replaces the bid you withdrew and will be considered when the auction closes."],
        cta_label="View auction", cta_path=_auction_path(p), notes=[SEALED_NOTE])


def bid_revised(p: dict) -> EmailContent:
    t, rev = _title(p), _int(p.get("revision"))
    return EmailContent(
        subject=f"Sealed bid revised: {t}", heading="Your sealed bid was revised",
        preheader="Only your latest revision will be considered.",
        paragraphs=[f"Your sealed bid on “{t}” was revised" + (f" (revision {rev})" if rev else "") +
                    ". Only your latest revision will be considered when the auction closes."],
        cta_label="View auction", cta_path=_auction_path(p), notes=[SEALED_NOTE])


def bid_withdrawn(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Bid withdrawn: {t}", heading="Your bid was withdrawn",
        preheader="It will not be considered unless you bid again.",
        paragraphs=[f"Your bid on “{t}” was withdrawn. It will not be considered unless you submit a "
                    "new sealed bid before the auction closes."],
        cta_label="View auction", cta_path=_auction_path(p))


# ---------------------------------------------------------------------------
# Results and cancellation (essential)
# ---------------------------------------------------------------------------
def result_won(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"You won: {t}", heading="Congratulations, you won",
        preheader="Sign in to see your result and the next steps.",
        paragraphs=[f"“{t}” has closed and your sealed bid was the highest valid bid.",
                    "Sign in to AURELOT to see your result and the next steps."],
        cta_label="View your result", cta_path=_auction_path(p), notes=[SEALED_NOTE])


def result_closed(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Auction closed: {t}", heading="The auction has closed",
        preheader="Your sealed bid was verified but was not the winning bid.",
        paragraphs=[f"“{t}” has closed. Your sealed bid was verified but was not the winning bid.",
                    "The verified results are available on the auction page."],
        cta_label="See the results", cta_path=_auction_path(p))


def result_reserve_not_met(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Closed without a sale: {t}", heading="Closed without a sale",
        preheader="The reserve price was not reached.",
        paragraphs=[f"“{t}” has closed without a sale: the highest valid bid did not reach the "
                    "reserve price."],
        cta_label="See the results", cta_path=_auction_path(p))


def result_not_considered(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Auction closed: {t}", heading="Your bid was not considered",
        preheader="Your bid was not valid at closing.",
        paragraphs=[f"“{t}” has closed. Your bid was not valid at closing and was not considered.",
                    "The results page explains how every sealed bid was verified."],
        cta_label="See the results", cta_path=_auction_path(p))


def result_withdrawn(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Auction closed: {t}", heading="The auction has closed",
        preheader="Your withdrawn bid was not considered.",
        paragraphs=[f"“{t}” has closed. Your bid was withdrawn before closing and was not considered."],
        cta_label="View auction", cta_path=_auction_path(p))


def auction_cancelled(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Auction cancelled: {t}", heading="The auction was cancelled",
        preheader="Your sealed bid was never opened.",
        paragraphs=[f"“{t}” was cancelled. Your sealed bid was never opened, and nothing further "
                    "is needed from you."],
        cta_label="Browse auctions", cta_path="/marketplace")


# ---------------------------------------------------------------------------
# Reminders (optional)
# ---------------------------------------------------------------------------
def closing_reminder(p: dict) -> EmailContent:
    t, when = _title(p), format_time(p.get("end_time"))
    closes = f"closes on {when}" if when else "closes within 24 hours"
    active = p.get("bid_active") is not False
    body = ("Your sealed bid is in. You can still revise or withdraw it until then." if active else
            "Your bid is withdrawn. You can submit a new sealed bid before it closes.")
    return EmailContent(
        subject=f"Closing soon: {t}", heading="This auction closes soon",
        preheader=f"“{t}” {closes}.",
        paragraphs=[f"“{t}” {closes}.", body],
        cta_label="Go to the auction", cta_path=_auction_path(p))


# ---------------------------------------------------------------------------
# The auction's Admin (optional)
# ---------------------------------------------------------------------------
ADMIN_OUTCOME = {
    "winner": "sold to the highest valid bid",
    "reserve_not_met": "closed without a sale (reserve not met)",
    "no_valid_bids": "closed without a sale (no valid bids)",
    "no_bids": "closed with no bids",
}


def admin_live(p: dict) -> EmailContent:
    t, when = _title(p), format_time(p.get("end_time"))
    return EmailContent(
        subject=f"Your auction is live: {t}", heading="Your auction is live",
        preheader="Bidders can now submit sealed bids.",
        paragraphs=[f"“{t}” is now accepting sealed bids" + (f" until {when}." if when else ".")],
        cta_label="Manage auction", cta_path=_admin_path(p))


def admin_closing(p: dict) -> EmailContent:
    t = _title(p)
    return EmailContent(
        subject=f"Bidding closed: {t}", heading="Bidding has closed",
        preheader="Sealed bids are being opened and verified.",
        paragraphs=[f"Bidding on “{t}” has closed. Sealed bids are being opened and verified; "
                    "you will get another email when the results are ready."],
        cta_label="Manage auction", cta_path=_admin_path(p))


def admin_results(p: dict) -> EmailContent:
    t, count = _title(p), _int(p.get("total_bids"))
    outcome = ADMIN_OUTCOME.get(clean(p.get("outcome"), 40), "closed")
    considered = "" if count is None else f" {count} {'bid' if count == 1 else 'bids'} considered."
    return EmailContent(
        subject=f"Results ready: {t}", heading="Results are ready",
        preheader=f"“{t}”: {outcome}.",
        paragraphs=[f"The results for “{t}” are ready: {outcome}.{considered}"],
        cta_label="View results", cta_path=_admin_path(p))


# ---------------------------------------------------------------------------
# The Owner
# ---------------------------------------------------------------------------
PROVIDERS = {"groq": "GroqCloud", "gemini": "Google Gemini"}
METRICS = {"registered_accounts": "registered accounts", "sealed_bids": "sealed bids placed",
           "auctions_sold": "auctions sold"}


def _quota(p: dict) -> tuple[str, str]:
    provider = PROVIDERS.get(clean(p.get("provider"), 20), "An AI provider")
    used, limit = _int(p.get("used")), _int(p.get("limit"))
    return provider, (f" ({used}/{limit} requests)" if used is not None and limit else "")


def owner_quota_limit(p: dict) -> EmailContent:
    provider, usage = _quota(p)
    return EmailContent(
        subject=f"AI limit reached: {provider}", heading="AI provider limit reached",
        preheader="AURELOT is using its non-AI fallbacks.",
        paragraphs=[f"{provider} has reached its daily request limit{usage}. AURELOT uses its non-AI "
                    "fallbacks until the limit resets."],
        cta_label="Open quota monitoring", cta_path="/owner?section=quotas")


def owner_quota_warning(p: dict) -> EmailContent:
    provider, usage = _quota(p)
    pct = _int(p.get("threshold"))
    return EmailContent(
        subject=f"{provider} at {pct}% of its daily AI limit" if pct else f"{provider} nearing its AI limit",
        heading="AI usage warning", preheader="Usage is approaching the daily limit.",
        paragraphs=[f"{provider} has used {pct}% of its daily request limit{usage}." if pct else
                    f"{provider} is approaching its daily request limit{usage}."],
        cta_label="Open quota monitoring", cta_path="/owner?section=quotas")


def owner_milestone(p: dict) -> EmailContent:
    n, metric = _int(p.get("threshold")), METRICS.get(clean(p.get("metric"), 40), "platform activity")
    figure = f"{n:,}" if n is not None else "A new"
    return EmailContent(
        subject=f"Milestone: {figure} {metric}", heading="Platform milestone",
        preheader=f"AURELOT reached {figure} {metric}.",
        paragraphs=[f"AURELOT has reached {figure} {metric}. These are aggregate counts only."],
        cta_label="Open the Owner console", cta_path="/owner")


BUILDERS: dict[str, Callable[[dict], EmailContent]] = {
    f.__name__: f for f in (
        bid_submitted, bid_resubmitted, bid_revised, bid_withdrawn,
        result_won, result_closed, result_reserve_not_met, result_not_considered, result_withdrawn,
        auction_cancelled, closing_reminder, admin_live, admin_closing, admin_results,
        owner_quota_limit, owner_quota_warning, owner_milestone,
    )
}

CATEGORY_LABELS = {
    "bid_receipts": "bid receipts",
    "closing_reminders": "closing reminders",
    "admin_lifecycle": "auction lifecycle updates",
    "owner_alerts": "Owner alerts",
}

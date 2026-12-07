"""Render an outbox row into subject + HTML + plain text (Phase C).

Jinja2 with autoescaping on the HTML layout and StrictUndefined everywhere: a missing
variable is an error, never an empty hole. Every piece of text comes from
app/mail/catalog.py, which only ever sees the template's allow-listed params.
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.mail import catalog, tokens

_ENV_HTML = Environment(loader=FileSystemLoader(Path(__file__).with_name("templates")),
                        autoescape=select_autoescape(["html"]), undefined=StrictUndefined,
                        trim_blocks=True, lstrip_blocks=True)
_ENV_TEXT = Environment(loader=FileSystemLoader(Path(__file__).with_name("templates")),
                        autoescape=False, undefined=StrictUndefined, keep_trailing_newline=True)

EYEBROWS = {
    "essential": "Auction update",
    "bid_receipts": "Bid receipt",
    "closing_reminders": "Reminder",
    "admin_lifecycle": "Auction management",
    "owner_alerts": "Owner alert",
}
ESSENTIAL_REASON = ("You are receiving this because it concerns an auction or account you are part of. "
                    "Essential emails cannot be switched off.")


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str
    headers: dict[str, str]


class UnknownTemplate(ValueError):
    pass


def render(template: str, category: str, params: dict, *, user_id: UUID, app_url: str, api_url: str,
           token_secret: str | None) -> RenderedEmail:
    builder = catalog.BUILDERS.get(template)
    if builder is None:
        raise UnknownTemplate(template)
    content = builder(dict(params))
    subject = catalog.clean(content.subject, 180)
    headers: dict[str, str] = {}
    unsubscribe_url = preferences_url = None
    if category in tokens.OPTIONAL_CATEGORIES:
        token = tokens.make_token(token_secret, user_id, category)
        unsubscribe_url = f"{app_url}/email/unsubscribe?token={token}"
        preferences_url = f"{app_url}/account#email-preferences"
        # RFC 8058 one-click: the mailbox provider POSTs to the API, which needs no sign-in.
        headers["List-Unsubscribe"] = f"<{api_url}/email/unsubscribe?token={token}>"
        headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        reason = (f"You are receiving this because {catalog.CATEGORY_LABELS[category]} are switched on "
                  "for your AURELOT account.")
    else:
        reason = ESSENTIAL_REASON
    context = {
        "subject": subject, "preheader": content.preheader, "eyebrow": EYEBROWS.get(category, "AURELOT"),
        "heading": content.heading, "paragraphs": content.paragraphs, "notes": content.notes,
        "cta_label": content.cta_label, "cta_url": f"{app_url}{content.cta_path}" if content.cta_path else None,
        "footer_reason": reason, "unsubscribe_url": unsubscribe_url, "preferences_url": preferences_url,
        "category_label": catalog.CATEGORY_LABELS.get(category, ""),
    }
    return RenderedEmail(
        subject=subject,
        html=_ENV_HTML.get_template("base.html").render(context),
        text=_ENV_TEXT.get_template("base.txt").render(context),
        headers=headers,
    )

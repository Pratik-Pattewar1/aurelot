"""Email preferences (signed in) and unsubscribe (public, token-based)."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from app.api.deps import CurrentUserDep, SessionDep
from app.services import email_center

router = APIRouter(tags=["email"])


class PreferenceChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bid_receipts: bool | None = None
    closing_reminders: bool | None = None
    admin_lifecycle: bool | None = None
    owner_alerts: bool | None = None


class UnsubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str


def _secret(request: Request) -> str | None:
    secret = request.app.state.settings.email_token_secret
    return secret.get_secret_value() if secret else None


@router.get("/me/email-preferences", summary="Your email preferences (essential emails are always on)")
async def read_preferences(user: CurrentUserDep, session: SessionDep) -> dict:
    return await email_center.get_preferences(session, user)


@router.patch("/me/email-preferences", summary="Switch optional email categories on or off")
async def update_preferences(user: CurrentUserDep, session: SessionDep, body: PreferenceChanges) -> dict:
    changes = {k: v for k, v in body.model_dump().items() if v is not None}
    return await email_center.update_preferences(session, user, changes)


@router.get("/email/unsubscribe", summary="Describe an unsubscribe link (changes nothing; safe for link scanners)")
async def describe_unsubscribe(request: Request, token: str) -> dict:
    return await email_center.describe_unsubscribe(_secret(request), token[:300])


@router.post("/email/unsubscribe", summary="Unsubscribe from one optional category (one-click, RFC 8058)")
async def unsubscribe(request: Request, session: SessionDep, token: str | None = None) -> dict:
    """The token comes from the query string (mailbox one-click POST, whose form body is just
    "List-Unsubscribe=One-Click") or from a JSON body (the confirmation page)."""
    if token is None and request.headers.get("content-type", "").startswith("application/json"):
        token = UnsubscribeRequest.model_validate(await request.json()).token
    return await email_center.unsubscribe(session, _secret(request), (token or "")[:300])

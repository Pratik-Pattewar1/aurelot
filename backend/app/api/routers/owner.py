"""Owner-only platform administration: analytics, accounts, audit log, AI quotas.

Aggregates and account metadata only: no route here reads a sealed bid.
"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator

from app.api.deps import OwnerDep, SessionDep
from app.services import accounts, ai_quota, email_center, owner_analytics

router = APIRouter(prefix="/owner", tags=["owner"])
Period = Literal["7", "30", "90", "all"]


@router.get("/overview", summary="Owner Dashboard: traffic, users, auctions, AI usage (aggregates only)")
async def overview(
    _: OwnerDep, session: SessionDep, request: Request,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    include_demo: bool = False,
) -> dict:
    return await owner_analytics.overview(session, getattr(request.app.state, "ai", None), days, include_demo)


@router.get("/registrations", summary="Registration statistics for users and admins")
async def registrations(_: OwnerDep, session: SessionDep, period: Period = "30") -> dict:
    return await accounts.registration_stats(session, period)


@router.get("/accounts", summary="Registered users or admins (Owner-only: includes IP and approximate location)")
async def account_directory(
    _: OwnerDep, session: SessionDep,
    role: Literal["bidder", "admin"] = "bidder", period: Period = "30",
    limit: Annotated[int, Query(ge=1, le=200)] = 50, offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> dict:
    return await accounts.directory(session, role, period, limit, offset, q)


@router.get("/accounts/{user_id}", summary="One account with suspension/activation history")
async def account_detail(user_id: UUID, _: OwnerDep, session: SessionDep) -> dict:
    return await accounts.account_detail(session, user_id)


class SuspendRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


@router.post("/accounts/{user_id}/suspend", status_code=status.HTTP_204_NO_CONTENT, summary="Suspend a user or admin")
async def suspend(user_id: UUID, body: SuspendRequest, owner: OwnerDep, session: SessionDep, request: Request) -> Response:
    await accounts.suspend(session, request.app.state.auth_admin, owner.id, user_id, body.reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/accounts/{user_id}/activate", status_code=status.HTTP_204_NO_CONTENT, summary="Reactivate a suspended account")
async def activate(user_id: UUID, owner: OwnerDep, session: SessionDep, request: Request) -> Response:
    await accounts.activate(session, request.app.state.auth_admin, owner.id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/diagnostics/client-ip", summary="What the backend observes as YOUR IP (verify proxy settings after deploying)")
async def client_ip_diagnostics(_: OwnerDep, request: Request) -> dict:
    s = request.app.state.settings
    return {
        "resolved_client_ip": accounts.client_ip(request, s.trusted_proxy_hops, s.trusted_client_ip_header),
        "socket_peer": request.client.host if request.client else None,
        "x_forwarded_for": request.headers.get("x-forwarded-for"),
        "cf_connecting_ip": request.headers.get("cf-connecting-ip"),
        "true_client_ip": request.headers.get("true-client-ip"),
        "trusted_proxy_hops": s.trusted_proxy_hops,
        "trusted_client_ip_header": s.trusted_client_ip_header or None,
        "hint": "resolved_client_ip should equal your public IP. On Render set TRUSTED_CLIENT_IP_HEADER=CF-Connecting-IP.",
    }


@router.get("/admin-activity", summary="Per-admin auction activity")
async def admin_activity(_: OwnerDep, session: SessionDep) -> list[dict]:
    return await accounts.admin_activity(session)


@router.get("/audit", summary="Platform audit log (hash-chained; read-only)")
async def audit_log(
    _: OwnerDep, session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50, offset: Annotated[int, Query(ge=0)] = 0,
    action: Annotated[str | None, Query(max_length=60, pattern=r"^[a-z_.]+$")] = None,
) -> dict:
    return await accounts.audit_log(session, limit, offset, action)


@router.get("/ai-quotas", summary="Provider quota status (documented, provider-reported or Owner-configured)")
async def ai_quotas(_: OwnerDep, session: SessionDep, request: Request) -> dict:
    return await ai_quota.status(session, request.app.state.settings)


class QuotaSetting(BaseModel):
    daily_request_limit: int | None = Field(default=None, gt=0, le=10_000_000)
    note: str | None = Field(default=None, max_length=300)


@router.patch("/ai-quotas/{provider}", summary="Set a verified daily request limit (labelled as configured)")
async def set_ai_quota(
    provider: Literal["gemini", "groq"], body: QuotaSetting, owner: OwnerDep, session: SessionDep, request: Request,
) -> dict:
    await ai_quota.configure(session, owner.id, provider, body.daily_request_limit, body.note)
    return await ai_quota.status(session, request.app.state.settings)


@router.get("/email-delivery", summary="Email delivery status (templates, statuses and error codes only; no addresses)")
async def email_delivery(_: OwnerDep, session: SessionDep, request: Request,
                         days: Annotated[int, Query(ge=1, le=365)] = 30) -> dict:
    config = getattr(request.app.state, "mail_config", None)
    mode = config.mode if config else request.app.state.settings.email_mode
    return await email_center.delivery_overview(session, mode, days)


@router.post("/email-delivery/{outbox_id}/retry", summary="Queue a failed email again (audited)")
async def retry_email(owner: OwnerDep, session: SessionDep, outbox_id: UUID) -> dict:
    return await email_center.retry(session, owner.id, outbox_id)

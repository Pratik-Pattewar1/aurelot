"""Owner account management, registration context and self-service deletion.

Security:
  * Only the Owner reaches these functions (OwnerDep in the router); the Owner can
    never be suspended or deleted (also enforced by triggers, migration 016).
  * Suspension is enforced on EVERY request (deps.get_current_user rejects
    suspended profiles, so a still-valid access token is useless), plus the
    Supabase account is banned (no new sign-in) and its sessions/refresh tokens
    are deleted.
  * Registration IP and approximate location are Owner-only (backend tables
    without client grants). Locations are never invented: failures are stored as
    a status and shown as "Unavailable".
"""

from __future__ import annotations

import ipaddress
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError, PermissionDeniedError
from app.db.session import unit_of_work
from app.repositories import audit

logger = logging.getLogger(__name__)

PERIODS = {"7": 7, "30": 30, "90": 90, "all": None}
REGISTRATION_CAPTURE_WINDOW = timedelta(hours=2)
BAN_DURATION = "876000h"  # ~100 years; lifted on activation


# --------------------------------------------------------------------- IP ---
def client_ip(request: Request, trusted_hops: int, trusted_header: str = "") -> str | None:
    """The client IP as observed by the backend (IPv4 or IPv6, normalised).

    Order of trust (all configured explicitly, never automatic):
      1. `trusted_header` (e.g. CF-Connecting-IP on Render, which Cloudflare overwrites on every
         request, so a caller cannot forge it);
      2. with `trusted_hops` = N > 0, the N-th address from the RIGHT of X-Forwarded-For (the one
         our own proxy appended; entries a client forged on the left are never used);
      3. otherwise the socket peer. Forwarded headers are ignored by default.
    """
    if trusted_header:
        value = request.headers.get(trusted_header, "").strip()
        return _normalise(value) if value else None
    if trusted_hops > 0:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= trusted_hops:
            candidate = chain[-trusted_hops]
            try:
                return _normalise(candidate)
            except ValueError:
                return None
        return None
    return _normalise(request.client.host) if request.client else None


def _normalise(value: str) -> str | None:
    """Canonical IPv4/IPv6 text; IPv4-mapped IPv6 (::ffff:a.b.c.d) becomes plain IPv4."""
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return str(addr)


async def geolocate(settings: Settings, ip: str | None) -> dict:
    """Approximate city/region/country for an IP. Never raises; never invents."""
    if not ip:
        return {"geo_status": "not_captured"}
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return {"geo_status": "not_captured"}
    if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
        return {"geo_status": "private_ip"}
    if not settings.geoip_enabled:
        return {"geo_status": "disabled"}
    try:
        async with httpx.AsyncClient(timeout=4, headers={"User-Agent": "SilentBidNetwork/1.0"}) as http:
            r = await http.get(settings.geoip_url.format(ip=addr))
        data = r.json() if r.status_code == 200 else {}
        if data.get("error") or not (data.get("country_name") or data.get("country")):
            return {"geo_status": "lookup_failed", "geo_source": "ipapi.co"}
        clean = lambda v: (str(v).strip()[:120] or None) if v else None  # noqa: E731
        return {"geo_status": "ok", "geo_source": "ipapi.co", "city": clean(data.get("city")),
                "region": clean(data.get("region")), "country": clean(data.get("country_name") or data.get("country"))}
    except Exception:
        logger.info("IP geolocation lookup failed")
        return {"geo_status": "lookup_failed", "geo_source": "ipapi.co"}


async def capture_registration(session: AsyncSession, settings: Settings, request: Request, user_id: UUID,
                               created_at: datetime) -> dict:
    """Record the IP observed at the first authenticated request after sign-up (once)."""
    if await session.scalar(text("select 1 from public.registration_context where user_id=:u"), {"u": user_id}):
        return {"recorded": False, "reason": "already_recorded"}
    if datetime.now(UTC) - created_at > REGISTRATION_CAPTURE_WINDOW:
        # Too long after sign-up: today's IP is not the registration IP. Record nothing rather than
        # something misleading; the dashboard shows "Not recorded at registration".
        return {"recorded": False, "reason": "outside_registration_window"}
    ip = client_ip(request, settings.trusted_proxy_hops, settings.trusted_client_ip_header)
    geo = await geolocate(settings, ip)
    await session.execute(text(
        """insert into public.registration_context (user_id, ip_address, city, region, country, geo_status, geo_source)
           values (:u, cast(:ip as inet), :city, :region, :country, :status, :source) on conflict do nothing"""),
        {"u": user_id, "ip": ip, "city": geo.get("city"), "region": geo.get("region"), "country": geo.get("country"),
         "status": geo["geo_status"], "source": geo.get("geo_source")})
    await session.commit()
    return {"recorded": True}


# ------------------------------------------------------- Supabase admin ---
class AuthAdmin:
    """Minimal Supabase Auth admin client (server-side secret key only)."""

    def __init__(self, settings: Settings):
        self._base = f"{settings.supabase_base_url}/auth/v1"
        self._key = settings.supabase_secret_key.get_secret_value() if settings.supabase_secret_key else None

    @property
    def configured(self) -> bool:
        return self._key is not None

    async def _call(self, method: str, path: str, json: dict | None = None) -> None:
        if not self._key:
            raise BusinessRuleError("Account administration needs SUPABASE_SECRET_KEY on the server",
                                    code="auth_admin_not_configured")
        async with httpx.AsyncClient(timeout=15) as http:
            r = await http.request(method, f"{self._base}{path}", json=json,
                                   headers={"apikey": self._key, "Authorization": f"Bearer {self._key}"})
        if r.status_code >= 400 and not (method == "DELETE" and r.status_code == 404):
            raise BusinessRuleError(f"Supabase Auth refused the change ({r.status_code})", code="auth_admin_failed")

    async def set_banned(self, user_id: UUID, banned: bool) -> None:
        await self._call("PUT", f"/admin/users/{user_id}", {"ban_duration": BAN_DURATION if banned else "none"})

    async def delete_user(self, user_id: UUID) -> None:
        await self._call("DELETE", f"/admin/users/{user_id}")


# --------------------------------------------------------- suspension ---
async def _target(session: AsyncSession, user_id: UUID) -> dict:
    row = (await session.execute(text(
        "select id, role::text as role, is_suspended from public.profiles where id=:u for update"), {"u": user_id})).mappings().one_or_none()
    if row is None:
        raise NotFoundError("Account not found")
    if row["role"] == "owner":
        raise PermissionDeniedError("The Owner account cannot be suspended or deactivated", code="owner_protected")
    return dict(row)


async def suspend(session: AsyncSession, auth: AuthAdmin, owner_id: UUID, user_id: UUID, reason: str) -> None:
    async with unit_of_work(session):
        target = await _target(session, user_id)
        if target["is_suspended"]:
            raise ConflictError("This account is already suspended", code="already_suspended")
        await session.execute(text(
            """update public.profiles set is_suspended = true, suspended_at = now(), suspended_by = :o,
                      suspension_reason = :r where id = :u"""), {"o": owner_id, "r": reason, "u": user_id})
        await session.execute(text(
            "insert into public.account_status_events (user_id, action, reason, actor_id) values (:u, 'suspended', :r, :o)"),
            {"u": user_id, "r": reason, "o": owner_id})
        await session.execute(text("delete from auth.sessions where user_id = :u"), {"u": user_id})  # refresh tokens cascade
        await audit.record(session, actor_id=owner_id, action="account.suspended", entity_type="profile",
                           entity_id=str(user_id), metadata={"role": target["role"], "reason": reason})
    # After commit: block new sign-ins. Even if this call failed, every API request is
    # already refused because the profile is suspended.
    await auth.set_banned(user_id, True)


async def activate(session: AsyncSession, auth: AuthAdmin, owner_id: UUID, user_id: UUID) -> None:
    async with unit_of_work(session):
        target = await _target(session, user_id)
        if not target["is_suspended"]:
            raise ConflictError("This account is already active", code="already_active")
        # Role is untouched: activation restores exactly the original role, never more.
        await session.execute(text(
            """update public.profiles set is_suspended = false, suspended_at = null, suspended_by = null,
                      suspension_reason = null where id = :u"""), {"u": user_id})
        await session.execute(text(
            "insert into public.account_status_events (user_id, action, actor_id) values (:u, 'activated', :o)"),
            {"u": user_id, "o": owner_id})
        await audit.record(session, actor_id=owner_id, action="account.activated", entity_type="profile",
                           entity_id=str(user_id), metadata={"role": target["role"]})
    await auth.set_banned(user_id, False)


# ---------------------------------------------------------- directory ---
_DIRECTORY_SQL = """
    select p.id, p.full_name, u.email, p.role::text as role, p.created_at, p.is_suspended,
           p.suspended_at, p.suspension_reason, u.last_sign_in_at,
           coalesce(u.raw_app_meta_data ->> 'provider', 'email') as auth_method,
           host(rc.ip_address) as ip_address, rc.city, rc.region, rc.country, rc.geo_status,
           (select count(*) from public.auctions a where a.created_by = p.id) as auctions_created,
           (select count(*) from public.auctions a where a.created_by = p.id and a.status <> 'draft') as auctions_published,
           (select count(*) from public.auctions a where a.created_by = p.id and a.status = 'closed') as auctions_completed,
           (select count(*) from public.bids b where b.bidder_id = p.id) as auctions_bid_on
    from public.profiles p
    join auth.users u on u.id = p.id
    left join public.registration_context rc on rc.user_id = p.id
"""


def _since(period: str) -> datetime | None:
    if period not in PERIODS:
        raise BusinessRuleError("period must be one of 7, 30, 90, all", code="invalid_period")
    days = PERIODS[period]
    return None if days is None else datetime.now(UTC) - timedelta(days=days)


async def directory(session: AsyncSession, role: str, period: str, limit: int, offset: int, q: str | None = None) -> dict:
    since = _since(period)
    where = ("p.role = cast(:role as public.app_role) and p.deleted_at is null"
             " and (cast(:since as timestamptz) is null or p.created_at >= :since)"
             " and (cast(:pat as text) is null or p.full_name ilike :pat or u.email ilike :pat)")
    pat = None
    if q and q.strip():
        pat = "%" + q.strip().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
    params = {"role": role, "since": since, "limit": limit, "offset": offset, "pat": pat}
    rows = (await session.execute(text(f"{_DIRECTORY_SQL} where {where} order by p.created_at desc, p.id limit :limit offset :offset"),
                                  params)).mappings().all()
    total = await session.scalar(text(
        f"select count(*) from public.profiles p join auth.users u on u.id = p.id where {where}"), params)
    return {"period": period, "since": since, "total": int(total or 0), "items": [dict(r) for r in rows],
            "window": ("All registrations" if since is None else
                       f"Rolling window: the last {PERIODS[period]} x 24 hours up to now (includes today).")}


async def account_detail(session: AsyncSession, user_id: UUID) -> dict:
    row = (await session.execute(text(f"{_DIRECTORY_SQL} where p.id = :u"), {"u": user_id})).mappings().one_or_none()
    if row is None:
        raise NotFoundError("Account not found")
    history = (await session.execute(text(
        """select e.action, e.reason, e.created_at, coalesce(a.full_name, '') as actor_name
           from public.account_status_events e left join public.profiles a on a.id = e.actor_id
           where e.user_id = :u order by e.created_at desc, e.id desc"""), {"u": user_id})).mappings().all()
    return {**dict(row), "status_history": [dict(h) for h in history]}


async def registration_stats(session: AsyncSession, period: str) -> dict:
    since = _since(period)
    totals = dict((await session.execute(text("""
        select count(*) filter (where role = 'bidder') as users_total,
               count(*) filter (where role = 'admin') as admins_total,
               count(*) filter (where role = 'bidder' and created_at >= now() - interval '7 days') as users_7d,
               count(*) filter (where role = 'bidder' and created_at >= now() - interval '30 days') as users_30d,
               count(*) filter (where role = 'bidder' and created_at >= now() - interval '90 days') as users_90d,
               count(*) filter (where role = 'admin' and created_at >= now() - interval '7 days') as admins_7d,
               count(*) filter (where role = 'admin' and created_at >= now() - interval '30 days') as admins_30d,
               count(*) filter (where role = 'admin' and created_at >= now() - interval '90 days') as admins_90d,
               count(*) filter (where is_suspended) as suspended
        from public.profiles"""))).mappings().one())
    first = since or await session.scalar(text("select min(created_at) from public.profiles")) or datetime.now(UTC)
    daily = (await session.execute(text("""
        select to_char(d, 'YYYY-MM-DD') as day,
               (select count(*) from public.profiles p where p.role = 'bidder'
                  and (p.created_at at time zone 'Asia/Kolkata')::date = d) as users,
               (select count(*) from public.profiles p where p.role = 'admin'
                  and (p.created_at at time zone 'Asia/Kolkata')::date = d) as admins
        from generate_series(greatest((cast(:first as timestamptz) at time zone 'Asia/Kolkata')::date,
                                      (now() at time zone 'Asia/Kolkata')::date - 364),
                             (now() at time zone 'Asia/Kolkata')::date, interval '1 day') d"""),
        {"first": first})).mappings().all()
    return {**totals, "period": period, "daily": [dict(d) for d in daily]}


async def admin_activity(session: AsyncSession) -> list[dict]:
    rows = (await session.execute(text("""
        select p.id, p.full_name, u.email, p.role::text as role, p.is_suspended,
               count(a.*) as created, count(a.*) filter (where a.status = 'draft') as drafts,
               count(a.*) filter (where a.status in ('scheduled', 'live', 'closing')) as active,
               count(a.*) filter (where a.status = 'closed') as completed,
               count(a.*) filter (where a.status = 'cancelled') as cancelled,
               count(r.*) filter (where r.outcome = 'winner') as successful,
               max(greatest(a.created_at, a.updated_at)) as last_activity
        from public.profiles p join auth.users u on u.id = p.id
        left join public.auctions a on a.created_by = p.id
        left join public.auction_results r on r.auction_id = a.id
        where p.role in ('admin', 'owner')
        group by p.id, u.email order by created desc"""))).mappings().all()
    return [dict(r) for r in rows]


async def audit_log(session: AsyncSession, limit: int, offset: int, action: str | None) -> dict:
    where = "(cast(:action as text) is null or l.action like :action || '%')"
    params = {"limit": limit, "offset": offset, "action": action}
    rows = (await session.execute(text(f"""
        select l.chain_seq, l.created_at, l.action, l.entity_type, l.entity_id, l.metadata,
               coalesce(p.full_name, '') as actor_name, p.role::text as actor_role
        from public.audit_logs l left join public.profiles p on p.id = l.actor_id
        where {where} order by l.chain_seq desc limit :limit offset :offset"""), params)).mappings().all()
    total = await session.scalar(text(f"select count(*) from public.audit_logs l where {where}"), params)
    return {"total": int(total or 0), "items": [dict(r) for r in rows]}


# ------------------------------------------------------ self-deletion ---
REAUTH_MAX_AGE_SECONDS = 300
_REAUTH_METHODS = {"password", "oauth"}
_OPEN = "('scheduled', 'live', 'closing')"


def recent_auth_age(claims: dict | None, now: float | None = None) -> float | None:
    """Seconds since the session last proved the password or Google account (JWT ``amr``), or None."""
    stamps = [int(a.get("timestamp", 0)) for a in (claims or {}).get("amr") or []
              if isinstance(a, dict) and a.get("method") in _REAUTH_METHODS]
    if not stamps:
        return None
    return (now if now is not None else datetime.now(UTC).timestamp()) - max(stamps)


async def deletion_preview(session: AsyncSession, user_id: UUID) -> dict:
    """What deleting this account would do. Shown to the person BEFORE they confirm."""
    r = (await session.execute(text(f"""
        select (u.encrypted_password is not null and u.encrypted_password <> '') as has_password,
               exists (select 1 from auth.identities i where i.user_id = u.id and i.provider = 'google') as has_google,
               (select count(*) from public.bids b where b.bidder_id = u.id) as bids,
               (select count(*) from public.bids b join public.auctions a on a.id = b.auction_id
                 where b.bidder_id = u.id and a.status in {_OPEN}
                   and b.withdrawn_at is null) as open_bids,  -- withdrawn (not re-submitted) is not binding
               (select count(*) from public.bid_events e where e.bidder_id = u.id) as bid_events,
               (select count(*) from public.auction_results r where r.winner_id = u.id) as wins,
               (select count(*) from public.auctions a where a.created_by = u.id and a.status = 'draft') as drafts,
               (select count(*) from public.auctions a where a.created_by = u.id and a.status in {_OPEN}) as active_auctions,
               (select count(*) from public.auctions a where a.created_by = u.id and a.status in ('closed', 'cancelled'))
                 as finished_auctions
        from auth.users u where u.id = :u"""), {"u": user_id})).mappings().one()
    d = {k: (int(v) if isinstance(v, int) and not isinstance(v, bool) else v) for k, v in r.items()}
    blockers = []
    if d["open_bids"]:
        blockers.append(f"You have sealed bids in {d['open_bids']} auction(s) that are still open. Your bid stays "
                        "binding until the auction closes, so the account can be deleted after it closes.")
    if d["active_auctions"]:
        blockers.append(f"You have {d['active_auctions']} scheduled or live auction(s). Close or cancel them first "
                        "(Admin → Auctions) so bidders are not left without a seller.")
    has_records = bool(d["bids"] or d["bid_events"] or d["wins"] or d["active_auctions"] or d["finished_auctions"])
    d.update(blockers=blockers, outcome="anonymize" if has_records else "erase",
             reauth_method="password" if d["has_password"] else "google" if d["has_google"] else "password")
    return d


async def _tombstone(session: AsyncSession, user_id: UUID, role: str, preview: dict) -> None:
    """Remove personal data but keep the account UUID that bids, results and the audit chain refer to."""
    async with unit_of_work(session):
        locked = await session.scalar(text("select role::text from public.profiles where id=:u for update"), {"u": user_id})
        if locked == "owner":
            raise PermissionDeniedError("The Owner account cannot be deleted", code="owner_protected")
        await session.execute(text(
            """update public.profiles set full_name = 'Deleted account', is_suspended = true, suspended_at = now(),
                      suspended_by = null, suspension_reason = 'Account deleted by its holder', deleted_at = now()
               where id = :u"""), {"u": user_id})
        for table in ("registration_context", "notifications", "oauth_role_confirmations", "account_status_events"):
            await session.execute(text(f"delete from public.{table} where user_id = :u"), {"u": user_id})
        # Sign-in credentials and every session (refresh tokens cascade from sessions).
        for table in ("identities", "sessions", "mfa_factors", "one_time_tokens", "flow_state"):
            await session.execute(text(f"delete from auth.{table} where user_id = :u"), {"u": user_id})
        await session.execute(text(
            """update auth.users set email = 'deleted+' || id::text || '@deleted.invalid', phone = null,
                      encrypted_password = '', raw_user_meta_data = '{}'::jsonb,
                      raw_app_meta_data = '{"provider": "deleted", "providers": []}'::jsonb,
                      confirmation_token = '', recovery_token = '', email_change = '', email_change_token_new = '',
                      email_change_token_current = '', reauthentication_token = '', phone_change = '',
                      phone_change_token = '', banned_until = '2999-12-31T00:00:00Z', updated_at = now()
               where id = :u"""), {"u": user_id})
        await audit.record(session, actor_id=None, action="account.self_deleted", entity_type="profile",
                           entity_id=str(user_id), metadata={
                               "role": role, "outcome": "anonymized", "bids_kept": preview["bids"],
                               "auctions_kept": preview["finished_auctions"], "wins_kept": preview["wins"]})


async def delete_self(session: AsyncSession, auth: AuthAdmin, storage, user_id: UUID, role: str,
                      claims: dict | None) -> dict:
    """Self-service deletion for Users and Admins (never the Owner).

    * Requires authentication within the last 5 minutes (password or Google re-entry).
    * Refused while the account has open sealed bids or active auctions (explained to the person).
    * Drafts are deleted. Without any auction record the account is erased completely; otherwise it
      becomes a pseudonymous tombstone so bids, commitments, results and the audit chain stay verifiable.
    """
    from app.services import auction_admin  # local import: avoids a module cycle

    if role == "owner":
        raise PermissionDeniedError("The Owner account cannot be deleted", code="owner_protected")
    age = recent_auth_age(claims)
    if age is None or age > REAUTH_MAX_AGE_SECONDS:
        raise PermissionDeniedError("Please confirm it is you (sign in again) before deleting your account",
                                    code="reauth_required")
    preview = await deletion_preview(session, user_id)
    if preview["blockers"]:
        raise ConflictError("This account cannot be deleted yet.", code="account_deletion_blocked")
    for d in (await session.execute(text(
            "select id, version from public.auctions where created_by=:u and status='draft'"), {"u": user_id})).all():
        await auction_admin.delete_draft(session, storage, user_id, d[0], d[1])
    if preview["outcome"] == "erase":
        async with unit_of_work(session):
            await audit.record(session, actor_id=None, action="account.self_deleted", entity_type="profile",
                               entity_id=str(user_id), metadata={"role": role, "outcome": "erased"})
        await auth.delete_user(user_id)  # Supabase Auth: removes sessions, identities; cascades to the profile
    else:
        await _tombstone(session, user_id, role, preview)
    return {"outcome": "erased" if preview["outcome"] == "erase" else "anonymized"}

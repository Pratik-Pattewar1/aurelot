"""Delivery adapters (Phase B). The provider is replaceable: the worker only knows `EmailProvider`.

Errors carry a short CODE only (e.g. "http_429", "network"). Response bodies, request
headers, API keys and recipient addresses are never logged or stored.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID

import httpx

logger = logging.getLogger("app.mail")


@dataclass(frozen=True)
class OutgoingEmail:
    outbox_id: UUID
    template: str
    to: str
    subject: str
    html: str
    text: str
    headers: dict[str, str]


@dataclass(frozen=True)
class SendResult:
    provider: str
    message_id: str


class TransientEmailError(Exception):
    """Worth retrying later (rate limit, provider outage, network)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class PermanentEmailError(Exception):
    """Retrying cannot help (rejected request, bad sender, invalid recipient)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class HeldBack(Exception):
    """Sandbox mode: the recipient is not on the allowlist. Recorded, never delivered."""


class EmailProvider(Protocol):
    name: str

    async def send(self, message: OutgoingEmail) -> SendResult: ...


class LogProvider:
    """EMAIL_MODE=log: nothing leaves the server. Logs ids only; optional local previews (dev/test)."""

    name = "log"

    def __init__(self, preview_dir: str | None = None):
        self.preview_dir = Path(preview_dir) if preview_dir else None

    async def send(self, message: OutgoingEmail) -> SendResult:
        logger.info("Email logged (not sent): outbox=%s template=%s", message.outbox_id, message.template)
        if self.preview_dir is not None:
            # Previews never include the recipient address.
            self.preview_dir.mkdir(parents=True, exist_ok=True)
            stem = self.preview_dir / f"{message.template}-{message.outbox_id}"
            stem.with_suffix(".html").write_text(message.html, encoding="utf-8")
            stem.with_suffix(".txt").write_text(f"Subject: {message.subject}\n\n{message.text}", encoding="utf-8")
        return SendResult("log", f"log-{message.outbox_id}")


class ResendProvider:
    """Resend REST API (POST /emails). One Idempotency-Key per outbox row, so a retry after a
    crash between "provider accepted" and "row marked sent" cannot deliver twice."""

    name = "resend"
    URL = "https://api.resend.com/emails"

    def __init__(self, api_key: str, sender: str, client: httpx.AsyncClient | None = None, timeout: float = 15.0):
        self._api_key = api_key
        self._sender = sender
        self._client = client
        self._timeout = timeout

    async def send(self, message: OutgoingEmail) -> SendResult:
        body = {"from": self._sender, "to": [message.to], "subject": message.subject,
                "html": message.html, "text": message.text}
        if message.headers:
            body["headers"] = message.headers
        headers = {"Authorization": f"Bearer {self._api_key}", "Idempotency-Key": f"aurelot-email-{message.outbox_id}"}
        try:
            if self._client is not None:
                response = await self._client.post(self.URL, json=body, headers=headers, timeout=self._timeout)
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.post(self.URL, json=body, headers=headers, timeout=self._timeout)
        except httpx.HTTPError:
            raise TransientEmailError("network") from None   # no exception text: it may echo the request
        status = response.status_code
        if 200 <= status < 300:
            try:
                message_id = str(response.json().get("id") or "")[:200]
            except ValueError:
                message_id = ""
            return SendResult(self.name, message_id or "accepted")
        if status in (408, 409, 425, 429) or status >= 500:   # 409: concurrent idempotent request in flight
            raise TransientEmailError(f"http_{status}")
        raise PermanentEmailError(f"http_{status}")


class SandboxProvider:
    """EMAIL_MODE=sandbox: delivers through the real provider ONLY to allowlisted addresses."""

    def __init__(self, inner: EmailProvider, allowlist: frozenset[str]):
        self._inner = inner
        self._allowlist = allowlist
        self.name = f"sandbox:{inner.name}"

    async def send(self, message: OutgoingEmail) -> SendResult:
        if message.to.strip().lower() not in self._allowlist:
            raise HeldBack()
        result = await self._inner.send(message)
        return SendResult(self.name, result.message_id)


def build_provider(settings, config) -> EmailProvider:
    """The adapter for the validated mode (see app.mail.modes.validate)."""
    if config.mode == "log":
        return LogProvider(config.preview_dir)
    resend = ResendProvider(settings.resend_api_key.get_secret_value(), config.sender)
    if config.mode == "sandbox":
        return SandboxProvider(resend, config.allowlist)
    return resend

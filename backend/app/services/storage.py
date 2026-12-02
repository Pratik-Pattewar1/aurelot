"""Minimal Supabase Storage client (backend only).

Uses SUPABASE_SECRET_KEY, which bypasses Storage RLS. It must never be sent
to the browser. Browsers only ever receive public object URLs.
"""

import logging

import httpx

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError

logger = logging.getLogger("app.storage")

PUBLIC_CACHE_SECONDS = 300


class StorageClient:
    def __init__(self, settings: Settings, http: httpx.AsyncClient | None = None):
        self._base = f"{settings.supabase_base_url}/storage/v1"
        self._bucket = settings.storage_bucket
        self._key = settings.supabase_secret_key.get_secret_value() if settings.supabase_secret_key else None
        self._http = http or httpx.AsyncClient(timeout=30)

    @property
    def configured(self) -> bool:
        return self._key is not None

    def public_url(self, path: str) -> str:
        return f"{self._base}/object/public/{self._bucket}/{path}"

    def _headers(self) -> dict[str, str]:
        if not self._key:
            raise ServiceUnavailableError(
                "Image storage is not configured on the server", code="storage_not_configured"
            )
        return {"apikey": self._key, "Authorization": f"Bearer {self._key}"}

    async def upload(self, path: str, data: bytes, content_type: str) -> None:
        headers = {
            **self._headers(),
            "Content-Type": content_type,
            "x-upsert": "false",
            # Short on purpose: the CDN keeps serving cached copies after deletion until
            # max-age expires, so a removed photo stays reachable for at most 5 minutes.
            "Cache-Control": f"max-age={PUBLIC_CACHE_SECONDS}",
        }
        try:
            r = await self._http.post(f"{self._base}/object/{self._bucket}/{path}", content=data, headers=headers)
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError("Image storage is unreachable", code="storage_unavailable") from exc
        if r.status_code >= 300:
            logger.error("Storage upload failed: HTTP %s", r.status_code)
            raise ServiceUnavailableError("Image upload failed", code="storage_error")

    async def delete(self, paths: list[str]) -> None:
        """Best effort: a leftover object is harmless (unreferenced, random name)."""
        if not paths or not self._key:
            return
        try:
            r = await self._http.request(
                "DELETE", f"{self._base}/object/{self._bucket}", json={"prefixes": paths}, headers=self._headers()
            )
            if r.status_code >= 300:
                logger.warning("Storage delete failed: HTTP %s", r.status_code)
        except httpx.HTTPError:
            logger.warning("Storage delete failed: network error")

    async def aclose(self) -> None:
        await self._http.aclose()

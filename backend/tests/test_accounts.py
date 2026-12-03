"""Trusted-proxy client IP and geolocation guards (no network)."""

from types import SimpleNamespace

from app.core.config import Settings
from app.services.accounts import client_ip, geolocate


def _req(peer, xff=None):
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": xff} if xff else {})


def test_forwarded_headers_are_ignored_without_trusted_proxies():
    assert client_ip(_req("203.0.113.5", "1.2.3.4"), 0) == "203.0.113.5"


def test_with_one_trusted_proxy_the_rightmost_entry_is_used_and_forged_left_entries_are_ignored():
    assert client_ip(_req("10.0.0.1", "6.6.6.6, 198.51.100.7"), 1) == "198.51.100.7"
    assert client_ip(_req("10.0.0.1", "not-an-ip"), 1) is None
    assert client_ip(_req("10.0.0.1"), 1) is None


def test_trusted_edge_header_is_used_only_when_configured():
    req = SimpleNamespace(client=SimpleNamespace(host="10.0.0.7"),
                          headers={"cf-connecting-ip": "8.8.8.8", "x-forwarded-for": "1.2.3.4"})
    assert client_ip(req, 0, "cf-connecting-ip") == "8.8.8.8"
    assert client_ip(req, 0, "") == "10.0.0.7"            # not configured -> header ignored (no spoofing)
    bad = SimpleNamespace(client=SimpleNamespace(host="10.0.0.7"), headers={"cf-connecting-ip": "not-an-ip"})
    assert client_ip(bad, 0, "cf-connecting-ip") is None


def test_ipv6_and_ipv4_mapped_addresses_are_normalised():
    assert client_ip(_req("2001:4860:4860::8888"), 0) == "2001:4860:4860::8888"
    assert client_ip(_req("::ffff:203.0.113.9"), 0) == "203.0.113.9"


async def test_private_and_missing_ips_are_never_located():
    s = Settings(_env_file=None, database_url="postgresql://u:p@h/d", supabase_url="https://x.supabase.co")
    assert (await geolocate(s, "127.0.0.1"))["geo_status"] == "private_ip"
    assert (await geolocate(s, "192.168.1.10"))["geo_status"] == "private_ip"
    assert (await geolocate(s, None))["geo_status"] == "not_captured"
    disabled = Settings(_env_file=None, database_url="postgresql://u:p@h/d", supabase_url="https://x.supabase.co", geoip_enabled=False)
    assert (await geolocate(disabled, "8.8.8.8"))["geo_status"] == "disabled"

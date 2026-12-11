"""SSRF-protected HTTP fetch with an on-disk response cache.

Only http and https. DNS answers are rejected when any address is private,
loopback, link-local, multicast, or otherwise non-global. Redirects are
followed manually, at most five, and each target is checked again. Bodies
are capped at 5 MB. text/html is the default; callers can allow JSON.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import socket
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from cito.config import Settings

request_lock = threading.Lock()
BODY_CAP = 5 * 1024 * 1024
TIMEOUT = 10.0
MAX_REDIRECTS = 5

_BLOCKED_NETS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
]


class FetchError(Exception):
    pass


class OfflineCacheMiss(FetchError):
    pass


class RetryableStatus(FetchError):
    pass


@dataclass(frozen=True)
class FetchResult:
    url: str
    final_url: str
    status: int
    content_type: str
    body: str
    fetched_at: str
    from_cache: bool


def is_blocked_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return True
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return True
    return any(ip in net for net in _BLOCKED_NETS)


def assert_public_url(url: str, *, resolve: bool = True) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise FetchError(f"refusing non-http(s) URL scheme {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise FetchError("refusing URL with embedded credentials")
    host = parsed.hostname.strip().rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise FetchError(f"refusing local host {host}")
    try:
        ipaddress.ip_address(host)
        literal = True
    except ValueError:
        literal = False
    if literal and is_blocked_ip(host):
        raise FetchError(f"refusing non-public address {host}")
    if resolve and not literal:
        try:
            infos = socket.getaddrinfo(
                host, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
        except socket.gaierror as exc:
            raise FetchError(f"DNS lookup failed for {host}") from exc
        if not infos:
            raise FetchError(f"DNS lookup returned no addresses for {host}")
        for info in infos:
            addr = str(info[4][0])
            if is_blocked_ip(addr):
                raise FetchError(f"refusing {host}: resolves to non-public address {addr}")


def _cache_path(cache_dir: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return cache_dir / "http" / f"{digest}.json"


def _load_cache(path: Path) -> FetchResult | None:
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    body = payload.get("body")
    if not isinstance(body, str):
        return None
    return FetchResult(
        url=str(payload.get("url") or ""),
        final_url=str(payload.get("final_url") or payload.get("url") or ""),
        status=int(payload.get("status") or 0),
        content_type=str(payload.get("content_type") or ""),
        body=body,
        fetched_at=str(payload.get("fetched_at") or ""),
        from_cache=True,
    )


def _write_cache(path: Path, result: FetchResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "url": result.url,
        "final_url": result.final_url,
        "status": result.status,
        "content_type": result.content_type,
        "body": result.body,
        "fetched_at": result.fetched_at,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _content_type_ok(header: str, allowed: set[str]) -> bool:
    base = header.split(";", 1)[0].strip().lower()
    return base in allowed


def _read_capped(response: httpx.Response) -> str:
    chunks: list[bytes] = []
    size = 0
    for chunk in response.iter_bytes():
        size += len(chunk)
        if size > BODY_CAP:
            raise FetchError("response exceeded 5 MB body cap")
        chunks.append(chunk)
    raw = b"".join(chunks)
    encoding = response.encoding or "utf-8"
    return raw.decode(encoding, errors="replace")


@retry(
    retry=retry_if_exception_type(RetryableStatus),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    stop=stop_after_attempt(5),
    reraise=True,
)
def _get_once(url: str, settings: Settings, allowed: set[str]) -> FetchResult:
    assert_public_url(url)
    headers = {
        "User-Agent": settings.resolved_user_agent(),
        "Accept": ", ".join(sorted(allowed)),
    }
    current = url
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            assert_public_url(current)
            try:
                response = client.get(current, headers=headers)
            except httpx.TransportError as exc:
                raise RetryableStatus(str(exc)) from exc
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    raise FetchError("redirect with no Location header")
                current = urljoin(current, location)
                continue
            if response.status_code in {429, 500, 502, 503, 504}:
                raise RetryableStatus(f"HTTP {response.status_code} from {current}")
            content_type = response.headers.get("content-type", "")
            if response.status_code >= 400:
                raise FetchError(f"HTTP {response.status_code} from {current}")
            if not _content_type_ok(content_type, allowed):
                raise FetchError(f"refusing content type {content_type!r}")
            body = _read_capped(response)
            return FetchResult(
                url=url,
                final_url=str(response.url),
                status=response.status_code,
                content_type=content_type.split(";", 1)[0].strip().lower(),
                body=body,
                fetched_at=datetime.now(UTC).isoformat(),
                from_cache=False,
            )
    raise FetchError("more than 5 redirects")


def cached_get(
    url: str,
    settings: Settings,
    *,
    allowed: set[str] | None = None,
) -> FetchResult:
    """Fetch `url`, or replay `data/cache/http` when offline or already stored."""
    accept = allowed or {"text/html"}
    path = _cache_path(settings.cache_dir, url)
    cached = _load_cache(path)
    if cached is not None:
        return cached
    if settings.offline:
        raise OfflineCacheMiss(f"offline cache miss for {url}")
    with request_lock:
        cached = _load_cache(path)
        if cached is not None:
            return cached
        result = _get_once(url, settings, accept)
        _write_cache(path, result)
        return result


def cache_metadata(cache_dir: Path, url: str) -> dict[str, Any] | None:
    path = _cache_path(cache_dir, url)
    if not path.is_file():
        return None
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return payload

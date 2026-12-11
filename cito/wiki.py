"""MediaWiki client for the English Wikipedia, with a committed response cache.

Requests are serial, send maxlag=5, and back off on 429, 5xx, and maxlag.
CITO_OFFLINE=1 never touches the network: a cache miss is an error.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from cito.config import Settings
from cito.fetch import RetryableStatus, request_lock

API = "https://en.wikipedia.org/w/api.php"
CONTENT_BATCH = 20


class WikiError(Exception):
    pass


class OfflineCacheMiss(WikiError):
    pass


@dataclass(frozen=True)
class RevisionMeta:
    revid: int
    parentid: int | None
    ts: str
    user: str | None
    comment: str | None
    size: int | None
    fetched_at: str


@dataclass(frozen=True)
class RevisionContent:
    revid: int
    parentid: int | None
    ts: str
    wikitext: str
    fetched_at: str


@dataclass(frozen=True)
class PageInfo:
    title: str
    pageid: int | None
    missing: bool
    fetched_at: str


def _canonical(params: dict[str, str]) -> str:
    blob = json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return API + "\n" + blob


def _cache_path(cache_dir: Path, params: dict[str, str]) -> Path:
    digest = hashlib.sha256(_canonical(params).encode("utf-8")).hexdigest()
    return cache_dir / "wiki" / f"{digest}.json"


def _base_params() -> dict[str, str]:
    return {"action": "query", "format": "json", "formatversion": "2", "maxlag": "5"}


def _now() -> str:
    return datetime.now(UTC).isoformat()


class WikiClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._content_index: dict[int, RevisionContent] | None = None

    def page(self, title: str) -> PageInfo:
        params = _base_params()
        params.update({"titles": title, "redirects": "1"})
        payload = self._call(params)
        pages = _pages(payload)
        if not pages:
            raise WikiError(f"no page object for {title}")
        page = pages[0]
        resolved = str(page.get("title") or title)
        missing = bool(page.get("missing") or page.get("invalid"))
        pageid = page.get("pageid")
        return PageInfo(
            title=resolved,
            pageid=int(pageid) if isinstance(pageid, int) else None,
            missing=missing,
            fetched_at=_fetched_at(payload),
        )

    def revision_list(self, title: str) -> list[RevisionMeta]:
        """Every revision, oldest first, without wikitext."""
        params = _base_params()
        params.update(
            {
                "prop": "revisions",
                "titles": title,
                "redirects": "1",
                "rvprop": "ids|timestamp|user|size|comment",
                "rvlimit": "max",
                "rvdir": "newer",
            }
        )
        out: list[RevisionMeta] = []
        fetched = ""
        while True:
            payload = self._call(params)
            fetched = _fetched_at(payload)
            for page in _pages(payload):
                if page.get("missing") or page.get("invalid"):
                    raise WikiError(f"article missing while listing revisions: {title}")
                for rev in page.get("revisions") or []:
                    if isinstance(rev, dict):
                        out.append(_meta(rev, fetched))
            token = _rvcontinue(payload)
            if token is None:
                break
            params = dict(params)
            params["rvcontinue"] = token
        out.sort(key=lambda item: (item.ts, item.revid))
        return out

    def revision_contents(self, revids: list[int]) -> dict[int, RevisionContent]:
        found: dict[int, RevisionContent] = {}
        for start in range(0, len(revids), CONTENT_BATCH):
            batch = revids[start : start + CONTENT_BATCH]
            if not batch:
                continue
            params = _base_params()
            params.update(
                {
                    "prop": "revisions",
                    "revids": "|".join(str(item) for item in batch),
                    "rvprop": "ids|timestamp|content",
                    "rvslots": "main",
                }
            )
            try:
                payload = self._call(params)
            except OfflineCacheMiss:
                indexed = self._indexed_contents()
                missing = [item for item in batch if item not in indexed]
                if missing:
                    listed = ",".join(str(item) for item in missing[:8])
                    raise OfflineCacheMiss(f"offline cache miss for revisions {listed}") from None
                for item in batch:
                    found[item] = indexed[item]
                continue
            fetched = _fetched_at(payload)
            for page in _pages(payload):
                for rev in page.get("revisions") or []:
                    if isinstance(rev, dict) and "revid" in rev and _rev_has_content(rev):
                        content = _content(rev, fetched)
                        found[content.revid] = content
        return found

    def _indexed_contents(self) -> dict[int, RevisionContent]:
        if self._content_index is not None:
            return self._content_index
        index: dict[int, RevisionContent] = {}
        directory = self.settings.cache_dir / "wiki"
        if directory.is_dir():
            for path in directory.glob("*.json"):
                payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
                fetched = _fetched_at(payload)
                for page in _pages(payload):
                    for rev in page.get("revisions") or []:
                        if isinstance(rev, dict) and "revid" in rev and _rev_has_content(rev):
                            content = _content(rev, fetched)
                            index[content.revid] = content
        self._content_index = index
        return index

    def _call(self, params: dict[str, str]) -> dict[str, Any]:
        path = _cache_path(self.settings.cache_dir, params)
        cached = _read_cache(path)
        if cached is not None:
            return cached
        if self.settings.offline:
            raise OfflineCacheMiss("offline cache miss for a MediaWiki request")
        with request_lock:
            cached = _read_cache(path)
            if cached is not None:
                return cached
            body = _request(params, self.settings.resolved_user_agent())
            record = {
                "url": API,
                "params": params,
                "fetched_at": _now(),
                "body": body,
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            time.sleep(0.2)
            return record


def _read_cache(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return payload


@retry(
    retry=retry_if_exception_type(RetryableStatus),
    wait=wait_exponential(multiplier=1, min=1, max=60),
    stop=stop_after_attempt(6),
    reraise=True,
)
def _request(params: dict[str, str], user_agent: str) -> dict[str, Any]:
    headers = {"User-Agent": user_agent, "Accept": "application/json"}
    try:
        response = httpx.get(API, params=params, headers=headers, timeout=30.0)
    except httpx.TransportError as exc:
        raise RetryableStatus(str(exc)) from exc
    if response.status_code in {429, 500, 502, 503, 504}:
        raise RetryableStatus(f"HTTP {response.status_code}")
    if response.status_code != 200:
        raise WikiError(f"MediaWiki HTTP {response.status_code}")
    body: dict[str, Any] = response.json()
    error = body.get("error")
    if isinstance(error, dict) and error.get("code") in {"maxlag", "ratelimited"}:
        retry_after = response.headers.get("retry-after")
        if retry_after and retry_after.isdigit():
            time.sleep(min(int(retry_after), 30))
        raise RetryableStatus(str(error.get("code")))
    return body


def _rvcontinue(payload: dict[str, Any]) -> str | None:
    candidates = [payload.get("body"), payload]
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        cont = candidate.get("continue")
        if isinstance(cont, dict) and "rvcontinue" in cont:
            return str(cont["rvcontinue"])
    return None


def _pages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    body = payload.get("body")
    if not isinstance(body, dict):
        body = payload
    query = body.get("query") if isinstance(body, dict) else None
    if not isinstance(query, dict):
        return []
    pages = query.get("pages")
    if not isinstance(pages, list):
        return []
    return [page for page in pages if isinstance(page, dict)]


def _fetched_at(payload: dict[str, Any]) -> str:
    value = payload.get("fetched_at")
    return str(value) if isinstance(value, str) else ""


def _meta(rev: dict[str, Any], fetched_at: str) -> RevisionMeta:
    parent = rev.get("parentid")
    size = rev.get("size")
    user = rev.get("user") if isinstance(rev.get("user"), str) else None
    if rev.get("userhidden"):
        user = None
    comment = rev.get("comment") if isinstance(rev.get("comment"), str) else None
    if rev.get("commenthidden"):
        comment = None
    return RevisionMeta(
        revid=int(rev["revid"]),
        parentid=int(parent) if isinstance(parent, int) and parent else None,
        ts=str(rev.get("timestamp") or ""),
        user=user,
        comment=comment,
        size=int(size) if isinstance(size, int) else None,
        fetched_at=fetched_at,
    )


def _rev_has_content(rev: dict[str, Any]) -> bool:
    slots = rev.get("slots")
    if isinstance(slots, dict):
        main = slots.get("main")
        if isinstance(main, dict) and isinstance(main.get("content"), str):
            return True
    return isinstance(rev.get("content"), str)


def _content(rev: dict[str, Any], fetched_at: str) -> RevisionContent:
    slots = rev.get("slots")
    text = ""
    if isinstance(slots, dict):
        main = slots.get("main")
        if isinstance(main, dict) and isinstance(main.get("content"), str):
            text = main["content"]
    if not text and isinstance(rev.get("content"), str):
        text = str(rev["content"])
    parent = rev.get("parentid")
    return RevisionContent(
        revid=int(rev["revid"]),
        parentid=int(parent) if isinstance(parent, int) and parent else None,
        ts=str(rev.get("timestamp") or ""),
        wikitext=text,
        fetched_at=fetched_at,
    )

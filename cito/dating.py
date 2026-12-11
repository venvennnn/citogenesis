"""Publication dates for a cited URL.

Priority, first hit wins: JSON-LD datePublished, article:published_time,
a time[datetime] value, htmldate's original date, the citation template
date, then the earliest Wayback CDX capture. A Wayback hit is only an
upper bound: it can show a source predates the claim, and it cannot by
itself show the source was published after the claim.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import extruct
from htmldate import find_date

from cito.config import Settings
from cito.fetch import FetchError, cached_get

_DAY = ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%B %d %Y", "%d %b %Y", "%b %d, %Y")
_MONTH = ("%Y-%m", "%B %Y", "%b %Y")
_YEAR = ("%Y",)
_TIME_ATTR = re.compile(r"<time\b[^>]*\bdatetime\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
_META_TIME = re.compile(
    r"<meta\b[^>]*(?:property|name)\s*=\s*[\"']article:published_time[\"'][^>]*content\s*=\s*[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
_TAG = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
_STYLE = re.compile(r"<style\b[^>]*>.*?</style>", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class DateAttempt:
    method: str
    confidence: str
    published: str | None
    epoch_start: int | None
    epoch_end: int | None


@dataclass
class DatedSource:
    published: str | None
    epoch_start: int | None
    epoch_end: int | None
    method: str | None
    confidence: str | None
    attempts: list[DateAttempt] = field(default_factory=list)
    phrase_in_page: bool | None = None
    fetched_at: str | None = None
    final_url: str | None = None


def parse_date_window(value: str) -> tuple[str, int, int] | None:
    """Return (normalised text, window start epoch, window end epoch) or None.

    The window covers every instant the partial date could mean. No missing
    day or month is filled in.
    """
    text = value.strip().replace("Z", "+00:00")
    if not text or text.lower() in {"unknown", "n.d.", "nd"}:
        return None
    iso = _from_iso(text)
    if iso is not None:
        return iso
    for fmt in _DAY:
        parsed = _try(text, fmt)
        if parsed is not None:
            return _day_window(parsed.year, parsed.month, parsed.day, f"{parsed:%Y-%m-%d}")
    for fmt in _MONTH:
        parsed = _try(text, fmt)
        if parsed is not None:
            return _month_window(parsed.year, parsed.month, f"{parsed:%Y-%m}")
    for fmt in _YEAR:
        parsed = _try(text, fmt)
        if parsed is not None and re.fullmatch(r"\d{4}", text):
            return _year_window(parsed.year, f"{parsed.year}")
    return None


def select_date(attempts: list[DateAttempt]) -> DateAttempt | None:
    order = ["jsonld", "opengraph", "html_time", "htmldate", "citation_template", "wayback_cdx"]
    by_method = {item.method: item for item in attempts if item.published}
    for method in order:
        chosen = by_method.get(method)
        if chosen is not None:
            return chosen
    return None


def html_contains(html: str, phrase: str) -> bool:
    from cito.wikitext import normalise

    cleaned = _STYLE.sub(" ", _SCRIPT.sub(" ", html))
    cleaned = _TAG.sub(" ", cleaned)
    return normalise(phrase) in normalise(cleaned)


def date_url(
    url: str | None,
    settings: Settings,
    *,
    template_date: str | None = None,
    archive_url: str | None = None,
    phrase: str | None = None,
) -> DatedSource:
    attempts: list[DateAttempt] = []
    phrase_in_page: bool | None = None
    fetched_at: str | None = None
    final_url: str | None = None
    page_html: str | None = None
    target = url
    if target:
        page_html, fetched_at, final_url = _html(target, settings)
        if page_html is None and archive_url:
            page_html, fetched_at, final_url = _html(archive_url, settings)
            target = archive_url
    if page_html:
        attempts.extend(_from_html(page_html))
        if phrase:
            phrase_in_page = html_contains(page_html, phrase)
    if template_date:
        attempts.append(_attempt("citation_template", "medium", template_date, upper_only=False))
    if url:
        attempts.append(_wayback(url, settings))
    chosen = select_date([item for item in attempts if item.published])
    return DatedSource(
        published=None if chosen is None else chosen.published,
        epoch_start=None if chosen is None else chosen.epoch_start,
        epoch_end=None if chosen is None else chosen.epoch_end,
        method=None if chosen is None else chosen.method,
        confidence=None if chosen is None else chosen.confidence,
        attempts=[item for item in attempts if item.published or item.method == "wayback_cdx"],
        phrase_in_page=phrase_in_page,
        fetched_at=fetched_at,
        final_url=final_url,
    )


def _html(url: str, settings: Settings) -> tuple[str | None, str | None, str | None]:
    try:
        result = cached_get(url, settings, allowed={"text/html"})
    except FetchError:
        return None, None, None
    return result.body, result.fetched_at, result.final_url


def _from_html(html: str) -> list[DateAttempt]:
    attempts: list[DateAttempt] = []
    for value in _jsonld_dates(html):
        hit = _attempt("jsonld", "high", value, upper_only=False)
        if hit.published:
            attempts.append(hit)
            break
    for value in _opengraph_dates(html):
        hit = _attempt("opengraph", "high", value, upper_only=False)
        if hit.published:
            attempts.append(hit)
            break
    for match in list(_TIME_ATTR.finditer(html)) + list(_META_TIME.finditer(html)):
        hit = _attempt("html_time", "high", match.group(1), upper_only=False)
        if hit.published:
            attempts.append(hit)
            break
    try:
        found = find_date(html, original_date=True, outputformat="%Y-%m-%d")
    except Exception:
        found = None
    if isinstance(found, str) and found and _htmldate_grounded(html, found):
        attempts.append(_attempt("htmldate", "high", found, upper_only=False))
    return attempts


def _htmldate_grounded(html: str, iso: str) -> bool:
    """Keep an htmldate hit only when that date is written in the document.

    htmldate can return a date assembled from unrelated numbers. A year that
    never appears in the page is not a publication date.
    """
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", iso):
        return False
    year, month_text, day_text = iso.split("-")
    if year not in html:
        return False
    if iso in html:
        return True
    month = int(month_text)
    day = str(int(day_text))
    names = (
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
    )
    lowered = html.lower()
    if names[month - 1] in lowered and re.search(rf"\b{day}\b", html):
        return True
    return bool(
        re.search(rf"\b{month_text}[/-]{day_text}\b", html)
        or re.search(rf"\b{day_text}[/-]{month_text}\b", html)
    )


def _jsonld_dates(html: str) -> list[str]:
    try:
        data = extruct.extract(html, syntaxes=["json-ld"], errors="ignore")
    except Exception:
        return []
    found: list[str] = []
    for node in data.get("json-ld") or []:
        _collect_datepublished(node, found)
    return found


def _collect_datepublished(node: Any, found: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key.lower() == "datepublished" and isinstance(value, str):
                found.append(value)
            else:
                _collect_datepublished(value, found)
    elif isinstance(node, list):
        for item in node:
            _collect_datepublished(item, found)


def _opengraph_dates(html: str) -> list[str]:
    try:
        data = extruct.extract(html, syntaxes=["opengraph"], errors="ignore")
    except Exception:
        return []
    found: list[str] = []
    for block in data.get("opengraph") or []:
        props = block.get("properties") if isinstance(block, dict) else None
        if not isinstance(props, list):
            continue
        for item in props:
            if (
                isinstance(item, (list, tuple))
                and len(item) == 2
                and item[0] == "article:published_time"
            ):
                if isinstance(item[1], str):
                    found.append(item[1])
    return found


def _wayback(url: str, settings: Settings) -> DateAttempt:
    cdx = (
        "https://web.archive.org/cdx/search/cdx?url="
        + quote(url, safe="")
        + "&output=json&limit=1&fl=timestamp,original,statuscode"
    )
    try:
        result = cached_get(cdx, settings, allowed={"application/json", "text/plain"})
    except FetchError:
        return DateAttempt("wayback_cdx", "upper_bound", None, None, None)
    try:
        rows = json.loads(result.body)
    except json.JSONDecodeError:
        return DateAttempt("wayback_cdx", "upper_bound", None, None, None)
    if not isinstance(rows, list) or len(rows) < 2 or not isinstance(rows[1], list) or not rows[1]:
        return DateAttempt("wayback_cdx", "upper_bound", None, None, None)
    stamp = str(rows[1][0])
    status = str(rows[1][2]) if len(rows[1]) > 2 else ""
    if not status.startswith("2"):
        return DateAttempt("wayback_cdx", "upper_bound", None, None, None)
    if not re.fullmatch(r"\d{14}", stamp):
        return DateAttempt("wayback_cdx", "upper_bound", None, None, None)
    parsed = datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    label = parsed.date().isoformat()
    _start, end = _day_bounds(parsed.year, parsed.month, parsed.day)
    return DateAttempt("wayback_cdx", "upper_bound", label, None, end)


def _attempt(method: str, confidence: str, value: str, *, upper_only: bool) -> DateAttempt:
    window = parse_date_window(value)
    if window is None:
        return DateAttempt(method, confidence, None, None, None)
    label, start, end = window
    if upper_only:
        return DateAttempt(method, confidence, label, None, end)
    return DateAttempt(method, confidence, label, start, end)


def _try(value: str, fmt: str) -> datetime | None:
    try:
        return datetime.strptime(value, fmt)
    except ValueError:
        return None


def _from_iso(value: str) -> tuple[str, int, int] | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    else:
        parsed = parsed.astimezone(UTC)
    if "T" in value:
        epoch = int(parsed.timestamp())
        return f"{parsed:%Y-%m-%d}", epoch, epoch
    if len(value) <= 4 and value.isdigit():
        return _year_window(parsed.year, f"{parsed.year}")
    if re.fullmatch(r"\d{4}-\d{2}", value):
        return _month_window(parsed.year, parsed.month, f"{parsed:%Y-%m}")
    return _day_window(parsed.year, parsed.month, parsed.day, f"{parsed:%Y-%m-%d}")


def _day_window(year: int, month: int, day: int, label: str) -> tuple[str, int, int]:
    start, end = _day_bounds(year, month, day)
    return label, start, end


def _month_window(year: int, month: int, label: str) -> tuple[str, int, int]:
    start = int(datetime(year, month, 1, tzinfo=UTC).timestamp())
    if month == 12:
        end = int(datetime(year + 1, 1, 1, tzinfo=UTC).timestamp()) - 1
    else:
        end = int(datetime(year, month + 1, 1, tzinfo=UTC).timestamp()) - 1
    return label, start, end


def _year_window(year: int, label: str) -> tuple[str, int, int]:
    start = int(datetime(year, 1, 1, tzinfo=UTC).timestamp())
    end = int(datetime(year + 1, 1, 1, tzinfo=UTC).timestamp()) - 1
    return label, start, end


def _day_bounds(year: int, month: int, day: int) -> tuple[int, int]:
    start = int(datetime(year, month, day, tzinfo=UTC).timestamp())
    end = start + 86400 - 1
    return start, end

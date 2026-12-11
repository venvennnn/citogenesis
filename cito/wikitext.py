"""Sentence splitting and citation detection for MediaWiki wikitext."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import mwparserfromhell

_WS = re.compile(r"\s+")
_CITE_NAME = re.compile(
    r"^(cite|sfn|harv|harvnb|harvtxt|citation(?!\s+needed))\b",
    re.IGNORECASE,
)
_REF_OPEN = re.compile(r"<ref\b[^>]*>", re.IGNORECASE)
_REF_CLOSE = re.compile(r"</ref\s*>", re.IGNORECASE)
_REF_SELF = re.compile(
    r"<ref\b[^>]*\bname\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s>/]+))[^>]*/>",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Citation:
    url: str | None
    title: str | None
    outlet: str | None
    date: str | None
    access_date: str | None
    archive_url: str | None
    archive_date: str | None
    isbn: str | None
    doi: str | None


@dataclass(frozen=True)
class ClaimSentence:
    sentence: str
    before: str | None
    after: str | None
    sourced: bool
    citations: list[Citation]


def normalise(text: str) -> str:
    return _WS.sub(" ", text).strip().casefold()


def phrase_in_wikitext(wikitext: str, phrase: str) -> bool:
    needle = normalise(phrase)
    if not needle:
        return False
    if needle in normalise(wikitext):
        return True
    try:
        plain = mwparserfromhell.parse(wikitext).strip_code()
    except Exception:
        return False
    return needle in normalise(str(plain))


def claim_sentence(wikitext: str, phrase: str) -> ClaimSentence | None:
    needle = normalise(phrase)
    spans = _sentence_spans(wikitext)
    for position, (start, end) in enumerate(spans):
        raw = wikitext[start:end]
        if needle not in normalise(raw) and needle not in normalise(_plain(raw)):
            continue
        citations = _citations_for_span(wikitext, raw)
        before = (
            _plain(wikitext[spans[position - 1][0] : spans[position - 1][1]]) if position else None
        )
        after = (
            _plain(wikitext[spans[position + 1][0] : spans[position + 1][1]])
            if position + 1 < len(spans)
            else None
        )
        return ClaimSentence(
            sentence=_plain(raw),
            before=before or None,
            after=after or None,
            sourced=bool(citations) or _span_is_sourced(wikitext, raw),
            citations=citations,
        )
    return None


def sentence_is_sourced(wikitext: str, phrase: str) -> bool:
    found = claim_sentence(wikitext, phrase)
    return bool(found and found.sourced)


def _plain(wikitext: str) -> str:
    try:
        text = str(mwparserfromhell.parse(wikitext).strip_code())
    except Exception:
        text = re.sub(r"<[^>]+>", " ", wikitext)
    return _WS.sub(" ", text).strip()


_QUOTES = set("\"'”’»")


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    index = 0
    curly = 0
    square = 0
    ref = 0
    length = len(text)
    while index < length:
        if text.startswith("{{", index):
            curly += 1
            index += 2
            continue
        if text.startswith("}}", index) and curly:
            curly -= 1
            index += 2
            continue
        if text.startswith("[[", index):
            square += 1
            index += 2
            continue
        if text.startswith("]]", index) and square:
            square -= 1
            index += 2
            continue
        if text.startswith("<!--", index):
            close = text.find("-->", index + 4)
            index = length if close < 0 else close + 3
            continue
        ref_open = _REF_OPEN.match(text, index)
        if ref_open and not text.startswith("</", index):
            tag = ref_open.group(0)
            if tag.endswith("/>"):
                index = ref_open.end()
                continue
            ref += 1
            index = ref_open.end()
            continue
        ref_close = _REF_CLOSE.match(text, index)
        if ref_close:
            ref = max(0, ref - 1)
            index = ref_close.end()
            continue
        if curly == 0 and square == 0 and ref == 0 and text[index] in ".!?":
            nxt = text[index + 1] if index + 1 < length else ""
            prev = text[index - 1] if index else ""
            if text[index] == "." and prev.isdigit() and nxt.isdigit():
                index += 1
                continue
            end = _sentence_end(text, index)
            if end is not None:
                spans.append((start, end))
                cursor = end
                while cursor < length and text[cursor].isspace():
                    cursor += 1
                start = cursor
                index = cursor
                continue
        index += 1
    if start < length and text[start:].strip():
        spans.append((start, length))
    return spans or ([(0, length)] if text else [])


def _sentence_end(text: str, index: int) -> int | None:
    """Return the span end when punctuation at ``index`` closes a sentence.

    A citation placed immediately after the terminator stays with that
    sentence. ``olingos.<ref>…</ref>`` does not swallow the following sentence.
    """
    cursor = index + 1
    while cursor < len(text) and text[cursor] in _QUOTES:
        cursor += 1
    if cursor >= len(text) or text[cursor].isspace() or _citation_at(text, cursor):
        return _consume_trailing_citations(text, cursor)
    return None


def _citation_at(text: str, index: int) -> bool:
    if text.startswith("<ref", index) and not text.startswith("</ref", index):
        return True
    if not text.startswith("{{", index):
        return False
    name = _template_name_at(text, index)
    return bool(name and _CITE_NAME.match(name))


def _template_name_at(text: str, index: int) -> str | None:
    match = re.match(r"\{\{\s*([^|}]+)", text[index:])
    if match is None:
        return None
    return match.group(1).strip()


def _consume_trailing_citations(text: str, index: int) -> int:
    end = index
    while True:
        cursor = end
        while cursor < len(text) and text[cursor].isspace():
            cursor += 1
        if text.startswith("<ref", cursor) and not text.startswith("</ref", cursor):
            nxt = _consume_ref(text, cursor)
        elif _citation_at(text, cursor):
            nxt = _consume_template(text, cursor)
        else:
            return end
        if nxt is None:
            return end
        end = nxt


def _consume_ref(text: str, index: int) -> int | None:
    match = _REF_OPEN.match(text, index)
    if match is None:
        return None
    if match.group(0).endswith("/>"):
        return match.end()
    close = _REF_CLOSE.search(text, match.end())
    if close is None:
        return None
    return close.end()


def _consume_template(text: str, index: int) -> int | None:
    if not text.startswith("{{", index):
        return None
    depth = 0
    cursor = index
    length = len(text)
    while cursor < length:
        if text.startswith("{{", cursor):
            depth += 1
            cursor += 2
            continue
        if text.startswith("}}", cursor):
            depth -= 1
            cursor += 2
            if depth == 0:
                return cursor
            continue
        cursor += 1
    return None


def _span_is_sourced(page: str, span: str) -> bool:
    if re.search(
        r"\{\{\s*(cite|sfn|harv|citation(?!\s+needed))\b",
        span,
        re.IGNORECASE,
    ):
        return True
    if re.search(r"<ref\b[^>]*>[\s\S]+?</ref>", span, re.IGNORECASE):
        return True
    names = _defined_ref_names(page)
    for match in _REF_SELF.finditer(span):
        name = next(group for group in match.groups() if group)
        if name in names:
            return True
    return False


def _defined_ref_names(page: str) -> set[str]:
    names: set[str] = set()
    try:
        code = mwparserfromhell.parse(page)
    except Exception:
        return names
    for tag in code.filter_tags(matches=lambda item: str(item.tag) == "ref"):
        if tag.self_closing:
            continue
        if not tag.has("name"):
            continue
        if str(tag.contents).strip():
            names.add(str(tag.get("name").value).strip())
    return names


def _citations_for_span(page: str, span: str) -> list[Citation]:
    chunks = [span]
    names = {next(group for group in match.groups() if group) for match in _REF_SELF.finditer(span)}
    if names:
        try:
            code = mwparserfromhell.parse(page)
        except Exception:
            code = None
        if code is not None:
            for tag in code.filter_tags(matches=lambda item: str(item.tag) == "ref"):
                if tag.self_closing or not tag.has("name"):
                    continue
                if str(tag.get("name").value).strip() in names:
                    chunks.append(str(tag.contents))
    found: list[Citation] = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for chunk in chunks:
        templated = _extract_citations(chunk)
        for citation in templated or _bare_url_citations(chunk):
            key = (citation.url, citation.isbn, citation.doi)
            if key in seen or key == (None, None, None):
                continue
            seen.add(key)
            found.append(citation)
    return found


def _bare_url_citations(wikitext: str) -> list[Citation]:
    found: list[Citation] = []
    for match in re.finditer(r"https?://[^\s\]|}<>\"]+", wikitext):
        url = match.group(0).rstrip(".,)")
        found.append(
            Citation(
                url=url,
                title=None,
                outlet=None,
                date=None,
                access_date=None,
                archive_url=None,
                archive_date=None,
                isbn=None,
                doi=None,
            )
        )
    return found


def _extract_citations(wikitext: str) -> list[Citation]:
    try:
        code = mwparserfromhell.parse(wikitext)
    except Exception:
        return []
    found: list[Citation] = []
    for template in code.filter_templates(recursive=True):
        name = str(template.name).strip()
        if not _CITE_NAME.match(name):
            continue
        found.append(
            Citation(
                url=_param(template, "url"),
                title=_param(template, "title"),
                outlet=_first_param(
                    template, ("newspaper", "work", "website", "publisher", "journal")
                ),
                date=_param(template, "date"),
                access_date=_first_param(template, ("access-date", "accessdate")),
                archive_url=_first_param(template, ("archive-url", "archiveurl")),
                archive_date=_first_param(template, ("archive-date", "archivedate")),
                isbn=_param(template, "isbn"),
                doi=_param(template, "doi"),
            )
        )
    return found


def _param(template: Any, name: str) -> str | None:
    if not template.has(name):
        return None
    value = str(template.get(name).value).strip()
    value = _WS.sub(" ", value)
    return value or None


def _first_param(template: Any, names: tuple[str, ...]) -> str | None:
    for name in names:
        value = _param(template, name)
        if value:
            return value
    return None

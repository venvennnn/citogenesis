"""Trace one claim from cached or live Wikipedia responses into the Relate store."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from cito.cases import CaseFile, DownstreamWork, load_cases
from cito.config import Settings
from cito.dating import DatedSource, date_url, parse_date_window
from cito.history import earliest_true
from cito.log import get_logger
from cito.store import Bundle, CiteIn, RevisionIn, SourceIn, Store, TransitionIn
from cito.verdict import decide
from cito.wiki import PageInfo, RevisionMeta, WikiClient, WikiError
from cito.wikitext import (
    Citation,
    claim_sentence,
    normalise,
    phrase_in_wikitext,
    sentence_is_sourced,
)

log = get_logger("cito.pipeline")


def claim_id_for(title: str, phrase: str) -> str:
    digest = hashlib.sha256(f"{title}\n{normalise(phrase)}".encode()).hexdigest()
    return digest[:16]


def run_trace(
    settings: Settings,
    store: Store,
    *,
    trace_id: str,
    article: str,
    phrase: str,
    case: CaseFile | None = None,
) -> str:
    if case is None:
        case = _matching_case(settings, article, phrase)
    claim_id = claim_id_for(article, phrase)
    store.update_trace(
        trace_id,
        article=article,
        phrase=phrase,
        claim_id=claim_id,
        status="running",
        step="resolve",
        progress=5,
    )
    wiki = WikiClient(settings)
    info = wiki.page(article)
    if info.missing:
        bundle = _empty_bundle(trace_id, info, phrase, claim_id, case, missing=True)
        bundle.verdict = "UNCHECKABLE"
        bundle.reasons = ["article_missing_or_deleted"]
        store.write_bundle(bundle)
        log.info("trace_uncheckable", trace_id=trace_id, article=info.title)
        return bundle.verdict
    claim_id = claim_id_for(info.title, phrase)
    store.update_trace(
        trace_id,
        article=info.title,
        phrase=phrase,
        claim_id=claim_id,
        status="running",
        step="revisions",
        progress=15,
        fetched_at=info.fetched_at,
    )
    metas = wiki.revision_list(info.title)
    texts = _Texts(metas, wiki, phrase)
    store.update_trace(
        trace_id,
        article=info.title,
        phrase=phrase,
        claim_id=claim_id,
        status="running",
        step="first_appearance",
        progress=35,
        fetched_at=info.fetched_at,
    )
    appearance = earliest_true(len(metas), texts.contains, prefetch=texts.prefetch)
    t0 = appearance.index
    store.update_trace(
        trace_id,
        article=info.title,
        phrase=phrase,
        claim_id=claim_id,
        status="running",
        step="citation",
        progress=60,
        fetched_at=info.fetched_at,
    )
    citation_at: int | None = None
    if t0 is not None:
        found = earliest_true(len(metas), texts.sourced, start=t0, prefetch=texts.prefetch)
        citation_at = found.index
    store.update_trace(
        trace_id,
        article=info.title,
        phrase=phrase,
        claim_id=claim_id,
        status="running",
        step="dating",
        progress=80,
        fetched_at=info.fetched_at,
    )
    if t0 is not None:
        texts.prefetch(t0, len(metas))
    cites, sources = _sources_and_cites(settings, texts, metas, t0, case)
    transitions = _transitions(texts, metas, appearance.transitions)
    fetched_values = [item.fetched_at for item in metas if item.fetched_at]
    fetched_values.append(info.fetched_at)
    fetched_at = max(fetched_values) if fetched_values else None
    bundle = Bundle(
        trace_id=trace_id,
        article_title=info.title,
        pageid=info.pageid,
        phrase=phrase,
        normalised=normalise(phrase),
        claim_id=claim_id,
        case_id=None if case is None else case.id,
        case_expected=None if case is None else case.expected,
        case_kind=None if case is None else case.kind,
        revisions=[_revision_in(item) for item in metas],
        transitions=transitions,
        sources=sources,
        cites=cites,
        fetched_at=fetched_at,
        status="running",
        step="graph",
        progress=90,
    )
    store.write_bundle(bundle)
    evidence = store.evidence(claim_id)
    verdict = decide(evidence)
    store.finish_trace(
        trace_id,
        claim_id=claim_id,
        case_id=None if case is None else case.id,
        verdict=verdict.name,
        reasons=verdict.reasons,
        fetched_at=fetched_at,
    )
    log.info(
        "trace_done",
        trace_id=trace_id,
        article=info.title,
        verdict=verdict.name,
        revisions=len(metas),
        t0=None if t0 is None else metas[t0].revid,
        t2=None if citation_at is None else metas[citation_at].revid,
    )
    return verdict.name


def rebuild(settings: Settings, store: Store) -> list[tuple[str, str]]:
    cases = load_cases(Path("cases"), settings.cache_dir)
    results: list[tuple[str, str]] = []
    for case in cases:
        verdict = run_trace(
            settings,
            store,
            trace_id=case.id,
            article=case.article,
            phrase=case.phrase,
            case=case,
        )
        results.append((case.id, verdict))
    return results


class _Texts:
    def __init__(self, metas: list[RevisionMeta], client: WikiClient, phrase: str) -> None:
        self.metas = metas
        self.client = client
        self.phrase = phrase
        self.text: dict[int, str] = {}

    def prefetch(self, start: int, end: int) -> None:
        missing = [index for index in range(start, end) if index not in self.text]
        if not missing:
            return
        found = self.client.revision_contents([self.metas[index].revid for index in missing])
        by_revid = {self.metas[index].revid: index for index in missing}
        for revid, content in found.items():
            index = by_revid.get(revid)
            if index is not None:
                self.text[index] = content.wikitext
        for index in missing:
            self.text.setdefault(index, "")

    def contains(self, index: int) -> bool:
        if index not in self.text:
            self.prefetch(index, index + 1)
        return phrase_in_wikitext(self.text[index], self.phrase)

    def sourced(self, index: int) -> bool:
        if index not in self.text:
            self.prefetch(index, index + 1)
        if not phrase_in_wikitext(self.text[index], self.phrase):
            return False
        return sentence_is_sourced(self.text[index], self.phrase)


def _sources_and_cites(
    settings: Settings,
    texts: _Texts,
    metas: list[RevisionMeta],
    t0: int | None,
    case: CaseFile | None,
) -> tuple[list[CiteIn], list[SourceIn]]:
    grouped: dict[str, SourceIn] = {}
    cites: list[CiteIn] = []
    seen_cite: set[tuple[int, str]] = set()
    earliest_cite: set[str] = set()
    if t0 is not None:
        for index in range(t0, len(metas)):
            if index not in texts.text:
                continue
            sentence = claim_sentence(texts.text[index], texts.phrase)
            if sentence is None or not sentence.citations:
                continue
            for citation in sentence.citations:
                source = _from_citation(settings, citation, texts.phrase)
                if source is None:
                    continue
                current = grouped.get(source.id)
                if current is None:
                    grouped[source.id] = source
                else:
                    _fill(current, source)
                if source.id in earliest_cite:
                    continue
                earliest_cite.add(source.id)
                key = (metas[index].revid, source.id)
                if key not in seen_cite:
                    seen_cite.add(key)
                    cites.append(CiteIn(revid=metas[index].revid, source_id=source.id))
    if case is not None:
        for work in case.downstream:
            source = _from_curated(settings, work, texts.phrase, grouped)
            grouped[source.id] = source
            _cites_for_work(texts, metas, t0, work, source.id, cites, seen_cite)
    return cites, list(grouped.values())


def _from_citation(settings: Settings, citation: Citation, phrase: str) -> SourceIn | None:
    if not (citation.url or citation.isbn or citation.doi):
        return None
    dated = date_url(
        citation.url,
        settings,
        template_date=citation.date,
        archive_url=citation.archive_url,
        phrase=phrase,
    )
    url = dated.final_url or citation.url
    return SourceIn(
        id=_source_key(url, citation.isbn, citation.doi),
        url=url,
        title=citation.title,
        outlet=citation.outlet,
        tier="other",
        published=dated.published,
        published_epoch=dated.epoch_start,
        published_epoch_end=dated.epoch_end,
        date_method=dated.method,
        date_confidence=dated.confidence,
        archive_url=citation.archive_url,
        fetched_at=dated.fetched_at,
        asserts=dated.phrase_in_page is True,
    )


def _from_curated(
    settings: Settings,
    work: DownstreamWork,
    phrase: str,
    existing: dict[str, SourceIn],
) -> SourceIn:
    source_id = _source_key(work.citation.url, work.citation.isbn, work.citation.doi)
    current = existing.get(source_id)
    dated = (
        date_url(
            work.citation.url,
            settings,
            template_date=work.date,
            phrase=phrase,
        )
        if work.citation.url
        else DatedSource(None, None, None, None, None)
    )
    if current is None:
        current = SourceIn(
            id=source_id,
            url=work.citation.url,
            title=work.title,
            outlet=work.publisher,
            tier=work.tier,
            published=dated.published,
            published_epoch=dated.epoch_start,
            published_epoch_end=dated.epoch_end,
            date_method=dated.method,
            date_confidence=dated.confidence,
            archive_url=None,
            fetched_at=dated.fetched_at,
            asserts=dated.phrase_in_page is True,
        )
    if not current.title:
        current.title = work.title
    if work.publisher:
        current.outlet = work.publisher
    current.tier = work.tier
    current.curated = True
    if work.tier == "debunk":
        current.debunks = True
        current.asserts = False
        current.repeats = False
    else:
        current.repeats = True
    # A curated date fills a missing start bound. An upper bound alone
    # (Wayback) cannot show that the source was published after t0.
    if work.date and (work.tier == "academic" or current.published_epoch is None):
        window = parse_date_window(work.date)
        if window is not None:
            label, start, end = window
            current.published = label
            current.published_epoch = start
            current.published_epoch_end = end
            current.date_method = "curated_record"
            current.date_confidence = "medium"
    if dated.phrase_in_page is True and work.tier != "debunk":
        current.asserts = True
    if current.published is None and work.date:
        window = parse_date_window(work.date)
        if window is not None:
            label, start, end = window
            current.published = label
            current.published_epoch = start
            current.published_epoch_end = end
            current.date_method = "curated_record"
            current.date_confidence = "medium"
    return current


def _cites_for_work(
    texts: _Texts,
    metas: list[RevisionMeta],
    t0: int | None,
    work: DownstreamWork,
    source_id: str,
    cites: list[CiteIn],
    seen: set[tuple[int, str]],
) -> None:
    if t0 is None:
        return
    needles = _needles(work)
    for index in range(t0, len(metas)):
        text = texts.text.get(index)
        if not text or not any(needle in text for needle in needles):
            continue
        key = (metas[index].revid, source_id)
        if key in seen:
            return
        seen.add(key)
        cites.append(CiteIn(revid=metas[index].revid, source_id=source_id))
        return


def _needles(work: DownstreamWork) -> list[str]:
    found: list[str] = []
    if work.citation.url:
        found.append(work.citation.url)
    if work.citation.doi:
        found.append(work.citation.doi)
    if work.citation.isbn:
        found.append(work.citation.isbn)
        digits = re.sub(r"[^0-9Xx]", "", work.citation.isbn)
        if digits:
            found.append(digits)
    return found


def _fill(current: SourceIn, extra: SourceIn) -> None:
    if current.published is None and extra.published is not None:
        current.published = extra.published
        current.published_epoch = extra.published_epoch
        current.published_epoch_end = extra.published_epoch_end
        current.date_method = extra.date_method
        current.date_confidence = extra.date_confidence
    if extra.asserts:
        current.asserts = True
    if not current.title and extra.title:
        current.title = extra.title
    if not current.outlet and extra.outlet:
        current.outlet = extra.outlet
    if not current.archive_url and extra.archive_url:
        current.archive_url = extra.archive_url
    if not current.fetched_at and extra.fetched_at:
        current.fetched_at = extra.fetched_at


def _transitions(
    texts: _Texts,
    metas: list[RevisionMeta],
    transitions: list[Any],
) -> list[TransitionIn]:
    out: list[TransitionIn] = []
    for item in transitions:
        sentence = None
        sourced: bool | None = None
        before = None
        after = None
        text = texts.text.get(item.index, "")
        if item.kind == "ADDED" and text:
            found = claim_sentence(text, texts.phrase)
            if found is not None:
                sentence = found.sentence[:4000]
                before = found.before[:1000] if found.before else None
                after = found.after[:1000] if found.after else None
                sourced = found.sourced
            elif phrase_in_wikitext(text, texts.phrase):
                sourced = None
        out.append(
            TransitionIn(
                revid=metas[item.index].revid,
                kind=item.kind,
                sourced=sourced,
                sentence=sentence,
                before=before,
                after=after,
            )
        )
    return out


def _revision_in(item: RevisionMeta) -> RevisionIn:
    return RevisionIn(
        revid=item.revid,
        parentid=item.parentid,
        ts=item.ts,
        epoch=_epoch(item.ts),
        user=item.user,
        comment=item.comment,
        size=item.size,
        fetched_at=item.fetched_at,
    )


def _empty_bundle(
    trace_id: str,
    info: PageInfo,
    phrase: str,
    claim_id: str,
    case: CaseFile | None,
    *,
    missing: bool,
) -> Bundle:
    return Bundle(
        trace_id=trace_id,
        article_title=info.title,
        pageid=info.pageid,
        phrase=phrase,
        normalised=normalise(phrase),
        claim_id=claim_id,
        case_id=None if case is None else case.id,
        case_expected=None if case is None else case.expected,
        case_kind=None if case is None else case.kind,
        missing=missing,
        fetched_at=info.fetched_at,
    )


def _matching_case(settings: Settings, article: str, phrase: str) -> CaseFile | None:
    root = Path("cases")
    if not root.exists():
        return None
    needle = normalise(phrase)
    for case in load_cases(root, settings.cache_dir):
        if case.article.casefold() == article.casefold() and normalise(case.phrase) == needle:
            return case
    return None


def _source_key(url: str | None, isbn: str | None, doi: str | None) -> str:
    if url:
        key = _canonical(url)
    elif isbn:
        key = "isbn:" + re.sub(r"[^0-9Xx]", "", isbn).upper()
    elif doi:
        key = "doi:" + doi.strip().casefold()
    else:
        raise WikiError("source has no url, isbn, or doi")
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _canonical(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.hostname:
        return url.strip()
    path = parsed.path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{parsed.scheme.lower()}://{parsed.hostname.lower()}{path}{query}"


def _epoch(ts: str) -> int | None:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp())

"""Verdicts are computed only from Cypher results. The strongest one is a suspicion."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

VerdictName = Literal[
    "LOOP_SUSPECTED",
    "ECHO_NO_LOOP",
    "CLEAN",
    "UNCHECKABLE",
    "INCONCLUSIVE",
]


@dataclass(frozen=True)
class Verdict:
    name: VerdictName
    reasons: list[str]
    counts: dict[str, int | float | None] = field(default_factory=dict)


def decide(evidence: dict[str, Any]) -> Verdict:
    """`evidence` holds the rows returned by the named queries, nothing else."""
    if evidence.get("missing"):
        return Verdict("UNCHECKABLE", ["article_missing_or_deleted"], _counts(evidence))
    adds = _rows(evidence, "adds")
    if not adds:
        return Verdict("INCONCLUSIVE", ["claim_not_found"], _counts(evidence))
    if _rows(evidence, "clearing"):
        return Verdict("CLEAN", ["source_predates_t0"], _counts(evidence))
    loops = _rows(evidence, "loops")
    if loops:
        reasons = [
            "unsourced_at_t0",
            "source_published_after_t0",
            "cited_after_publication",
            "no_source_before_t0",
        ]
        return Verdict("LOOP_SUSPECTED", reasons, _counts(evidence))
    earliest = adds[0]
    sourced = earliest.get("sourced")
    cites = _rows(evidence, "cites")
    if sourced is None:
        return Verdict("INCONCLUSIVE", ["t0_citation_unknown"], _counts(evidence))
    if cites and _undated_cited_sources(evidence):
        reasons = ["source_date_unknown"]
        if sourced is False:
            reasons.insert(0, "unsourced_at_t0")
        return Verdict("INCONCLUSIVE", reasons, _counts(evidence))
    if _rows(evidence, "echoes"):
        return Verdict("ECHO_NO_LOOP", ["press_repeat_not_cited_back"], _counts(evidence))
    if sourced is True:
        return Verdict("INCONCLUSIVE", ["sourced_at_t0", "citation_not_found"], _counts(evidence))
    if not cites:
        return Verdict("INCONCLUSIVE", ["citation_not_found"], _counts(evidence))
    return Verdict("INCONCLUSIVE", ["source_date_unknown"], _counts(evidence))


def _rows(evidence: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = evidence.get(key) or []
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]


def _undated_cited_sources(evidence: dict[str, Any]) -> bool:
    cited_ids = {row.get("source_id") for row in _rows(evidence, "cites")}
    sources = {row.get("id"): row for row in _rows(evidence, "sources")}
    for source_id in cited_ids:
        row = sources.get(source_id)
        if row is None:
            return True
        if row.get("epoch") is None or row.get("epoch_end") is None:
            return True
    return False


def _counts(evidence: dict[str, Any]) -> dict[str, int | float | None]:
    adds = _rows(evidence, "adds")
    unsourced = sum(1 for row in adds if row.get("sourced") is False)
    sources = _rows(evidence, "sources")
    downstream = [
        row for row in sources if row.get("rel") == "REPEATS" or row.get("curated") is True
    ]
    outlets = {
        str(row.get("outlet"))
        for row in downstream
        if row.get("outlet") and row.get("tier") == "press"
    }
    loops = _rows(evidence, "loops")
    years = _years_until_debunk(adds, _rows(evidence, "debunks"))
    return {
        "unsourced_edits": unsourced if adds else None,
        "outlets_repeating": len(outlets) if sources else (0 if adds else None),
        "downstream_works": len({row.get("id") for row in downstream}) if sources or adds else None,
        "loops_closed": len(loops) if adds else None,
        "years_until_debunk": years,
    }


def checks(evidence: dict[str, Any]) -> list[dict[str, str]]:
    if evidence.get("missing"):
        return [
            {
                "id": "claim_found",
                "state": "unknown",
                "detail": "Article missing or deleted",
            },
            {
                "id": "first_edit_uncited",
                "state": "unknown",
                "detail": "No revision text is available",
            },
            {
                "id": "cited_source_older",
                "state": "unknown",
                "detail": "No cited source to date",
            },
            {
                "id": "earlier_independent",
                "state": "unknown",
                "detail": "History is not available",
            },
        ]
    adds = _rows(evidence, "adds")
    if not adds:
        return [
            {
                "id": "claim_found",
                "state": "no",
                "detail": "Phrase not found in the scanned revisions",
            },
            {"id": "first_edit_uncited", "state": "unknown", "detail": "No first appearance"},
            {"id": "cited_source_older", "state": "unknown", "detail": "No first appearance"},
            {"id": "earlier_independent", "state": "unknown", "detail": "No first appearance"},
        ]
    sourced = adds[0].get("sourced")
    if sourced is False:
        citation_state, citation_detail = "yes", "First edit had no citation"
    elif sourced is True:
        citation_state, citation_detail = "no", "First edit already had a citation"
    else:
        citation_state, citation_detail = "unknown", "Citation state of the first edit is unknown"
    clearing = _rows(evidence, "clearing")
    loops = _rows(evidence, "loops")
    if clearing:
        older_state, older_detail = "yes", "A source is dated before the first appearance"
        earlier_state, earlier_detail = (
            "yes",
            str(clearing[0].get("title") or clearing[0].get("url") or "source"),
        )
    elif loops:
        older_state, older_detail = "no", "Cited source is newer than the claim"
        earlier_state, earlier_detail = "no", "No source dated before the first appearance"
    elif _undated_cited_sources(evidence) and _rows(evidence, "cites"):
        older_state, older_detail = "unknown", "A cited source has no publication date"
        earlier_state, earlier_detail = "unknown", "Not enough dated sources"
    else:
        older_state, older_detail = "unknown", "No dated citation to compare"
        earlier_state, earlier_detail = (
            "unknown",
            "No dated source before the first appearance was found",
        )
    return [
        {"id": "claim_found", "state": "yes", "detail": "Claim found in edit history"},
        {"id": "first_edit_uncited", "state": citation_state, "detail": citation_detail},
        {"id": "cited_source_older", "state": older_state, "detail": older_detail},
        {"id": "earlier_independent", "state": earlier_state, "detail": earlier_detail},
    ]


def _years_until_debunk(adds: list[dict[str, Any]], debunks: list[dict[str, Any]]) -> float | None:
    if not adds or not debunks:
        return None
    t0 = adds[0].get("epoch")
    published = debunks[0].get("epoch")
    confidence = debunks[0].get("confidence")
    if not isinstance(t0, int) or not isinstance(published, int):
        return None
    if confidence == "upper_bound":
        return None
    if published < t0:
        return None
    return round((published - t0) / 31_557_600, 1)

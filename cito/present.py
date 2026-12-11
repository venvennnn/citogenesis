"""JSON shapes shared by the API and the CLI. Every field is read from the graph."""

from __future__ import annotations

from typing import Any

from cito.layout import build_chart
from cito.verdict import checks, decide


def trace_document(row: dict[str, Any], evidence: dict[str, Any] | None) -> dict[str, Any]:
    status = str(row.get("status") or "queued")
    document: dict[str, Any] = {
        "id": row.get("id"),
        "status": status,
        "step": row.get("step"),
        "progress": row.get("progress"),
        "article": row.get("article"),
        "phrase": row.get("phrase"),
        "error": row.get("error"),
        "fetched_at": row.get("fetched_at"),
        "verdict": None,
        "reasons": [],
        "counts": {},
        "checks": [],
        "timeline": [],
        "diff": None,
    }
    if status != "done" or evidence is None:
        document["verdict"] = row.get("verdict")
        document["reasons"] = row.get("reasons") or []
        return document
    verdict = decide(evidence)
    document["verdict"] = verdict.name
    document["reasons"] = verdict.reasons
    document["counts"] = {key: value for key, value in verdict.counts.items() if value is not None}
    document["checks"] = checks(evidence)
    document["timeline"] = timeline(evidence)
    document["diff"] = diff(evidence)
    return document


def timeline(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for add in _rows(evidence, "adds"):
        sourced = add.get("sourced")
        if sourced is False:
            label = "Claim added, no citation"
        elif sourced is True:
            label = "Claim added with a citation"
        else:
            label = "Claim added, citation unknown"
        events.append(
            _event(
                "added",
                label,
                add.get("epoch"),
                add.get("ts"),
                add.get("revid"),
                add.get("source_url"),
            )
        )
    for cite in _rows(evidence, "cites"):
        title = cite.get("title") or cite.get("url") or "source"
        events.append(
            _event(
                "cited",
                f"Cites {title}",
                cite.get("epoch"),
                cite.get("ts"),
                cite.get("revid"),
                cite.get("source_url"),
            )
        )
    seen: set[str] = set()
    for source in _rows(evidence, "sources"):
        source_id = source.get("id")
        if not isinstance(source_id, str) or source_id in seen:
            continue
        seen.add(source_id)
        rel = source.get("rel")
        if rel == "DEBUNKS":
            kind = "debunk"
            label = "Debunk: " + str(source.get("title") or source.get("url") or "source")
        elif rel in {"REPEATS", "ASSERTS"}:
            kind = "source"
            label = str(
                source.get("title") or source.get("outlet") or source.get("url") or "Source"
            )
        else:
            continue
        events.append(
            _event(
                kind, label, source.get("epoch"), source.get("published"), None, source.get("url")
            )
        )
    events.sort(key=lambda item: (item["epoch"] is None, item["epoch"] or 0))
    return events


def diff(evidence: dict[str, Any]) -> dict[str, Any] | None:
    adds = _rows(evidence, "adds")
    if not adds:
        return None
    first = adds[0]
    return {
        "revid": first.get("revid"),
        "ts": first.get("ts"),
        "user": first.get("user"),
        "comment": first.get("comment"),
        "source_url": first.get("source_url"),
        "sourced": first.get("sourced"),
        "sentence": first.get("sentence"),
        "before": first.get("before_sentence"),
        "after": first.get("after_sentence"),
        "no_ref": first.get("sourced") is False,
    }


def chart_document(evidence: dict[str, Any], article: str, phrase: str) -> dict[str, Any]:
    return build_chart(evidence, article, phrase)


def _event(
    kind: str,
    label: str,
    epoch: Any,
    when: Any,
    revid: Any,
    url: Any,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "label": label,
        "epoch": epoch if isinstance(epoch, int) else None,
        "when": when if isinstance(when, str) and when else None,
        "revid": revid if isinstance(revid, int) else None,
        "url": url if isinstance(url, str) else None,
    }


def _rows(evidence: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = evidence.get(key) or []
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]

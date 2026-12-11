"""Turn claim evidence into swimlane chart JSON. Undated nodes get no x."""

from __future__ import annotations

from typing import Any

LANES: tuple[tuple[str, str, str], ...] = (
    ("wikipedia", "Wikipedia", "where it started"),
    ("press", "National press", "repeats it"),
    ("academic", "University presses", "cements it"),
    ("debunk", "Debunk", "traced it"),
    ("other", "Other sources", "dated elsewhere"),
)


def build_chart(evidence: dict[str, Any], article: str, phrase: str) -> dict[str, Any]:
    adds = _rows(evidence, "adds")
    cites = _rows(evidence, "cites")
    sources = _collapse_sources(_rows(evidence, "sources"))
    loops = {(row.get("source_id"), row.get("cite_revid")) for row in _rows(evidence, "loops")}
    nodes: dict[str, dict[str, Any]] = {}
    for add in adds:
        nodes[_rev_id(add)] = _revision_node(add, article, "Claim added")
    for cite in cites:
        label = "Cites " + str(cite.get("title") or cite.get("url") or "a source")
        nodes.setdefault(_rev_id(cite), _revision_node(cite, article, label))
    for source in sources.values():
        nodes[f"src:{source['id']}"] = _source_node(source)
    edges = _edges(adds, cites, sources, loops, nodes)
    used = {node["lane"] for node in nodes.values()}
    lanes = [
        {"id": lane_id, "label": label, "subtitle": subtitle}
        for lane_id, label, subtitle in LANES
        if lane_id in used
    ]
    index = {lane["id"]: position for position, lane in enumerate(lanes)}
    placed: list[dict[str, Any]] = []
    for node in nodes.values():
        lane = str(node["lane"])
        if lane not in index:
            continue
        epoch = node.get("epoch")
        undated = not isinstance(epoch, int)
        placed.append(
            {
                **node,
                "x": None if undated else epoch,
                "y": index[lane],
                "undated": undated,
            }
        )
    placed.sort(key=lambda item: (item["undated"], item["y"], item["x"] or 0))
    return {
        "lanes": lanes,
        "nodes": placed,
        "edges": edges,
        "summary": _summary(article, phrase, placed, edges),
    }


def _edges(
    adds: list[dict[str, Any]],
    cites: list[dict[str, Any]],
    sources: dict[str, dict[str, Any]],
    loops: set[tuple[Any, Any]],
    nodes: dict[str, dict[str, Any]],
) -> list[dict[str, str]]:
    edges: list[dict[str, str]] = []
    origin = _rev_id(adds[0]) if adds else None
    seen: set[tuple[str, str, str]] = set()

    def add(source: str, target: str, kind: str) -> None:
        if source not in nodes or target not in nodes or source == target:
            return
        key = (source, target, kind)
        if key in seen:
            return
        seen.add(key)
        edges.append(
            {"id": f"{kind}:{source}:{target}", "source": source, "target": target, "type": kind}
        )

    for source in sources.values():
        sid = f"src:{source['id']}"
        rels = source["rels"]
        if origin and ("REPEATS" in rels or "ASSERTS" in rels):
            add(origin, sid, "repeats")
        if "DEBUNKS" in rels and origin:
            add(sid, origin, "debunk")
    for cite in cites:
        sid = f"src:{cite.get('source_id')}"
        target = _rev_id(cite)
        kind = (
            "cites_back" if (cite.get("source_id"), cite.get("revid")) in loops else "unconfirmed"
        )
        add(sid, target, kind)
    for source in sources.values():
        if "REPEATS" not in source["rels"]:
            continue
        cited = any(row.get("source_id") == source["id"] for row in cites)
        if not cited and origin:
            add(f"src:{source['id']}", origin, "unconfirmed")
    return edges


def _collapse_sources(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        source_id = row.get("id")
        if not isinstance(source_id, str):
            continue
        current = out.setdefault(source_id, {**row, "rels": set()})
        rel = row.get("rel")
        if isinstance(rel, str):
            current["rels"].add(rel)
        if row.get("outlet") and not current.get("outlet"):
            current["outlet"] = row.get("outlet")
    return out


def _revision_node(row: dict[str, Any], article: str, label: str) -> dict[str, Any]:
    return {
        "id": _rev_id(row),
        "label": label,
        "lane": "wikipedia",
        "epoch": row.get("epoch") if isinstance(row.get("epoch"), int) else None,
        "detail": article,
        "provenance": {
            "source_url": row.get("source_url"),
            "method": "mediawiki_api",
            "confidence": "high",
            "fetched_at": row.get("fetched_at"),
        },
    }


def _source_node(source: dict[str, Any]) -> dict[str, Any]:
    tier = source.get("tier") if source.get("tier") in {lane[0] for lane in LANES} else "other"
    if "DEBUNKS" in source["rels"]:
        tier = "debunk"
    title = source.get("title") or source.get("outlet") or source.get("url") or "Source"
    return {
        "id": f"src:{source['id']}",
        "label": str(title),
        "lane": tier,
        "epoch": source.get("epoch") if isinstance(source.get("epoch"), int) else None,
        "detail": source.get("published"),
        "provenance": {
            "source_url": source.get("source_url") or source.get("url"),
            "method": source.get("method"),
            "confidence": source.get("confidence"),
            "fetched_at": source.get("fetched_at"),
        },
    }


def _summary(
    article: str, phrase: str, nodes: list[dict[str, Any]], edges: list[dict[str, str]]
) -> str:
    counts = {
        kind: sum(1 for edge in edges if edge["type"] == kind)
        for kind in ("repeats", "cites_back", "unconfirmed", "debunk")
    }
    dated = [node["label"] for node in nodes if not node["undated"]]
    undated = [node["label"] for node in nodes if node["undated"]]
    parts = [
        f"Claim {phrase!r} on {article}.",
        (
            f"{counts['repeats']} repeat edges, {counts['cites_back']} cite-back edges, "
            f"{counts['unconfirmed']} unconfirmed, {counts['debunk']} debunk."
        ),
    ]
    if dated:
        parts.append("Dated: " + "; ".join(dated) + ".")
    if undated:
        parts.append("Undated, not placed on the time axis: " + "; ".join(undated) + ".")
    return " ".join(parts)


def _rev_id(row: dict[str, Any]) -> str:
    return f"rev:{row.get('revid')}"


def _rows(evidence: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = evidence.get(key) or []
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]

"""All Relate access. One writing open at a time, always on the calling thread."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import relate

from cito import queries
from cito.schema import SCHEMA_STATEMENTS

_CHUNK = 200


@dataclass
class RevisionIn:
    revid: int
    parentid: int | None
    ts: str
    epoch: int | None
    user: str | None
    comment: str | None
    size: int | None
    fetched_at: str | None


@dataclass
class TransitionIn:
    revid: int
    kind: str
    sourced: bool | None
    sentence: str | None
    before: str | None
    after: str | None


@dataclass
class SourceIn:
    id: str
    url: str | None
    title: str | None
    outlet: str | None
    tier: str
    published: str | None
    published_epoch: int | None
    published_epoch_end: int | None
    date_method: str | None
    date_confidence: str | None
    archive_url: str | None
    fetched_at: str | None
    asserts: bool = False
    repeats: bool = False
    debunks: bool = False
    curated: bool = False


@dataclass
class CiteIn:
    revid: int
    source_id: str


@dataclass
class Bundle:
    trace_id: str
    article_title: str
    pageid: int | None
    phrase: str
    normalised: str
    claim_id: str
    case_id: str | None = None
    case_expected: str | None = None
    case_kind: str | None = None
    missing: bool = False
    revisions: list[RevisionIn] = field(default_factory=list)
    transitions: list[TransitionIn] = field(default_factory=list)
    sources: list[SourceIn] = field(default_factory=list)
    cites: list[CiteIn] = field(default_factory=list)
    fetched_at: str | None = None
    verdict: str | None = None
    reasons: list[str] = field(default_factory=list)
    status: str = "done"
    step: str = "done"
    progress: int = 100
    error: str | None = None


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._schema_ready = False

    @contextmanager
    def session(self) -> Iterator[Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            db = relate.Database(path=str(self.path))
            try:
                if not self._schema_ready:
                    for statement in SCHEMA_STATEMENTS:
                        db.execute(statement)
                    self._schema_ready = True
                yield db
            finally:
                db.close()

    def ping(self) -> bool:
        with self.session() as db:
            rows = _rows(db, "RETURN 1 AS ok", None)
        return bool(rows and rows[0].get("ok") == 1)

    def update_trace(
        self,
        trace_id: str,
        *,
        article: str,
        phrase: str,
        claim_id: str | None,
        status: str,
        step: str,
        progress: int,
        error: str | None = None,
        fetched_at: str | None = None,
    ) -> None:
        with self.session() as db:
            db.execute(
                """
                MERGE (t:Trace {id:$id})
                SET t.article = $article, t.phrase = $phrase, t.claim_id = $claim_id,
                    t.status = $status, t.step = $step, t.progress = $progress,
                    t.error = $error, t.fetched_at = $fetched_at
                """,
                {
                    "id": trace_id,
                    "article": article,
                    "phrase": phrase,
                    "claim_id": claim_id,
                    "status": status,
                    "step": step,
                    "progress": progress,
                    "error": error,
                    "fetched_at": fetched_at,
                },
            )

    def write_bundle(self, bundle: Bundle) -> None:
        with self.session() as db:
            _write_bundle(db, bundle)

    def finish_trace(
        self,
        trace_id: str,
        *,
        claim_id: str,
        case_id: str | None,
        verdict: str,
        reasons: list[str],
        fetched_at: str | None,
    ) -> None:
        with self.session() as db:
            db.execute(
                """
                MATCH (t:Trace {id:$id})
                SET t.status = 'done', t.step = 'done', t.progress = 100, t.error = NULL,
                    t.verdict = $verdict, t.reasons = $reasons, t.fetched_at = $fetched_at,
                    t.claim_id = $claim
                """,
                {
                    "id": trace_id,
                    "verdict": verdict,
                    "reasons": reasons,
                    "fetched_at": fetched_at,
                    "claim": claim_id,
                },
            )
            if case_id:
                db.execute(
                    """
                    MATCH (k:Case {id:$id})
                    SET k.actual = $verdict
                    """,
                    {"id": case_id, "verdict": verdict},
                )

    def trace_row(self, trace_id: str) -> dict[str, Any] | None:
        with self.session() as db:
            rows = _rows(
                db,
                """
                MATCH (t:Trace {id:$id})
                RETURN t.id AS id, t.article AS article, t.phrase AS phrase,
                       t.claim_id AS claim_id, t.status AS status, t.step AS step,
                       t.progress AS progress, t.error AS error, t.verdict AS verdict,
                       t.reasons AS reasons, t.fetched_at AS fetched_at
                """,
                {"id": trace_id},
            )
        return rows[0] if rows else None

    def evidence(self, claim_id: str) -> dict[str, Any]:
        with self.session() as db:
            flag = _rows(
                db,
                "MATCH (c:Claim {id:$claim}) RETURN c.missing AS missing",
                {"claim": claim_id},
            )
            return {
                "loops": _rows(db, queries.LOOP, {"claim": claim_id}),
                "clearing": _rows(db, queries.CLEARING, {"claim": claim_id}),
                "echoes": _rows(db, queries.ECHO, {"claim": claim_id}),
                "adds": _rows(db, queries.ADDS, {"claim": claim_id}),
                "sources": _rows(db, queries.SOURCES, {"claim": claim_id}),
                "cites": _rows(db, queries.CITES, {"claim": claim_id}),
                "debunks": _rows(db, queries.DEBUNKS, {"claim": claim_id}),
                "missing": bool(flag and flag[0].get("missing")),
            }

    def case_rows(self) -> list[dict[str, Any]]:
        with self.session() as db:
            return _rows(
                db,
                """
                MATCH (k:Case)-[:TRACES]->(c:Claim)
                RETURN k.id AS id, k.expected AS expected, k.kind AS kind,
                       k.actual AS actual, c.id AS claim_id, c.phrase AS phrase
                ORDER BY k.id
                LIMIT 200
                """,
                None,
            )

    def snapshot_bytes(self) -> bytes:
        with self._lock:
            if not self.path.is_file():
                raise FileNotFoundError(self.path)
            db = relate.Database(path=str(self.path))
            try:
                db.execute("RETURN 1")
            finally:
                db.close()
            return self.path.read_bytes()


def _write_bundle(db: Any, bundle: Bundle) -> None:
    article_id = f"en:{bundle.article_title}"
    source_url = "https://en.wikipedia.org/wiki/" + quote(bundle.article_title.replace(" ", "_"))
    db.execute(
        """
        MERGE (a:Article {id:$id})
        SET a.title = $title, a.pageid = $pageid, a.lang = 'en', a.missing = $missing,
            a.source_url = $source_url, a.method = 'mediawiki_api',
            a.fetched_at = $fetched_at, a.confidence = 'high'
        """,
        {
            "id": article_id,
            "title": bundle.article_title,
            "pageid": bundle.pageid,
            "missing": bundle.missing,
            "source_url": source_url,
            "fetched_at": bundle.fetched_at,
        },
    )
    db.execute(
        """
        MERGE (c:Claim {id:$id})
        SET c.phrase = $phrase, c.normalised = $normalised, c.missing = $missing,
            c.source_url = $source_url, c.method = 'mediawiki_api',
            c.fetched_at = $fetched_at, c.confidence = 'high'
        """,
        {
            "id": bundle.claim_id,
            "phrase": bundle.phrase,
            "normalised": bundle.normalised,
            "missing": bundle.missing,
            "source_url": source_url,
            "fetched_at": bundle.fetched_at,
        },
    )
    _replace_claim_edges(db, bundle.claim_id)
    if bundle.case_id:
        db.execute(
            """
            MERGE (k:Case {id:$id})
            SET k.expected = $expected, k.kind = $kind, k.actual = $actual
            WITH k
            MATCH (c:Claim {id:$claim})
            MERGE (k)-[:TRACES]->(c)
            """,
            {
                "id": bundle.case_id,
                "expected": bundle.case_expected,
                "kind": bundle.case_kind,
                "actual": bundle.verdict,
                "claim": bundle.claim_id,
            },
        )
    for chunk in _chunks([_revision_row(item, bundle.article_title) for item in bundle.revisions]):
        db.execute(
            """
            UNWIND $rows AS row
            MERGE (r:Revision {id: row.id})
            SET r.revid = row.revid, r.parentid = row.parentid, r.ts = row.ts,
                r.epoch = row.epoch, r.user = row.user, r.comment = row.comment,
                r.size = row.size, r.source_url = row.source_url,
                r.method = 'mediawiki_api', r.fetched_at = row.fetched_at,
                r.confidence = 'high'
            WITH r
            MATCH (a:Article {id:$article})
            MERGE (a)-[:HAS_REVISION]->(r)
            """,
            {"rows": chunk, "article": article_id},
        )
    parent_rows = [
        {"id": f"rev:{item.revid}", "parent": f"rev:{item.parentid}"}
        for item in bundle.revisions
        if item.parentid is not None
    ]
    known = {f"rev:{item.revid}" for item in bundle.revisions}
    parent_rows = [row for row in parent_rows if row["parent"] in known]
    for chunk in _chunks(parent_rows):
        db.execute(
            """
            UNWIND $rows AS row
            MATCH (r:Revision {id: row.id})
            MATCH (p:Revision {id: row.parent})
            MERGE (r)-[:PARENT]->(p)
            """,
            {"rows": chunk},
        )
    adds = [_transition_row(item) for item in bundle.transitions if item.kind == "ADDED"]
    removes = [_transition_row(item) for item in bundle.transitions if item.kind == "REMOVED"]
    for chunk in _chunks(adds):
        db.execute(
            """
            UNWIND $rows AS row
            MATCH (r:Revision {id: row.id})
            MATCH (c:Claim {id: $claim})
            MERGE (r)-[a:ADDED]->(c)
            SET a.sourced = row.sourced, a.sentence = row.sentence,
                a.before = row.before, a.after = row.after
            """,
            {"rows": chunk, "claim": bundle.claim_id},
        )
    for chunk in _chunks(removes):
        db.execute(
            """
            UNWIND $rows AS row
            MATCH (r:Revision {id: row.id})
            MATCH (c:Claim {id: $claim})
            MERGE (r)-[:REMOVED]->(c)
            """,
            {"rows": chunk, "claim": bundle.claim_id},
        )
    for chunk in _chunks([_source_row(item) for item in bundle.sources]):
        db.execute(
            """
            UNWIND $rows AS row
            MERGE (s:Source {id: row.id})
            SET s.url = row.url, s.title = row.title, s.tier = row.tier,
                s.published = row.published, s.published_epoch = row.published_epoch,
                s.published_epoch_end = row.published_epoch_end,
                s.date_method = row.date_method, s.date_confidence = row.date_confidence,
                s.archive_url = row.archive_url, s.fetched_at = row.fetched_at,
                s.source_url = row.url, s.method = row.date_method,
                s.confidence = row.date_confidence
            """,
            {"rows": chunk},
        )
    _link(db, bundle, "ASSERTS", [item for item in bundle.sources if item.asserts])
    _link(db, bundle, "REPEATS", [item for item in bundle.sources if item.repeats])
    _link(db, bundle, "DEBUNKS", [item for item in bundle.sources if item.debunks])
    outlets = [
        {"id": _outlet_id(item.outlet), "name": item.outlet, "tier": item.tier, "source": item.id}
        for item in bundle.sources
        if item.outlet
    ]
    for chunk in _chunks(outlets):
        db.execute(
            """
            UNWIND $rows AS row
            MERGE (o:Outlet {id: row.id})
            SET o.name = row.name, o.tier = row.tier
            WITH o, row
            MATCH (s:Source {id: row.source})
            MERGE (s)-[:PUBLISHED_BY]->(o)
            """,
            {"rows": chunk},
        )
    cite_rows = [{"id": f"rev:{item.revid}", "source": item.source_id} for item in bundle.cites]
    for chunk in _chunks(cite_rows):
        db.execute(
            """
            UNWIND $rows AS row
            MATCH (r:Revision {id: row.id})
            MATCH (s:Source {id: row.source})
            MERGE (r)-[c:CITES {for_claim: $claim}]->(s)
            """,
            {"rows": chunk, "claim": bundle.claim_id},
        )
    db.execute(
        """
        MERGE (t:Trace {id:$id})
        SET t.article = $article, t.phrase = $phrase, t.claim_id = $claim,
            t.status = $status, t.step = $step, t.progress = $progress,
            t.error = $error, t.verdict = $verdict, t.reasons = $reasons,
            t.fetched_at = $fetched_at
        """,
        {
            "id": bundle.trace_id,
            "article": bundle.article_title,
            "phrase": bundle.phrase,
            "claim": bundle.claim_id,
            "status": bundle.status,
            "step": bundle.step,
            "progress": bundle.progress,
            "error": bundle.error,
            "verdict": bundle.verdict,
            "reasons": bundle.reasons,
            "fetched_at": bundle.fetched_at,
        },
    )


def _replace_claim_edges(db: Any, claim_id: str) -> None:
    """Drop this claim's edges before MERGE so a re-trace does not keep stale cites."""
    db.execute(
        """
        MATCH (c:Claim {id:$claim})
        MATCH ()-[rel:ADDED|REMOVED|ASSERTS|REPEATS|DEBUNKS]->(c)
        DELETE rel
        """,
        {"claim": claim_id},
    )
    db.execute(
        """
        MATCH ()-[rel:CITES {for_claim:$claim}]->()
        DELETE rel
        """,
        {"claim": claim_id},
    )


def _link(db: Any, bundle: Bundle, rel: str, sources: list[SourceIn]) -> None:
    rows = [{"id": item.id, "curated": item.curated} for item in sources]
    if rel not in {"ASSERTS", "REPEATS", "DEBUNKS"}:
        raise ValueError(rel)
    statement = f"""
        UNWIND $rows AS row
        MATCH (s:Source {{id: row.id}})
        MATCH (c:Claim {{id: $claim}})
        MERGE (s)-[rel:{rel}]->(c)
        SET rel.curated = row.curated
    """
    for chunk in _chunks(rows):
        db.execute(statement, {"rows": chunk, "claim": bundle.claim_id})


def _revision_row(item: RevisionIn, title: str) -> dict[str, Any]:
    return {
        "id": f"rev:{item.revid}",
        "revid": item.revid,
        "parentid": item.parentid,
        "ts": item.ts or None,
        "epoch": item.epoch,
        "user": item.user,
        "comment": item.comment,
        "size": item.size,
        "source_url": "https://en.wikipedia.org/w/index.php?title="
        + quote(title.replace(" ", "_"))
        + f"&oldid={item.revid}",
        "fetched_at": item.fetched_at,
    }


def _transition_row(item: TransitionIn) -> dict[str, Any]:
    return {
        "id": f"rev:{item.revid}",
        "sourced": item.sourced,
        "sentence": item.sentence,
        "before": item.before,
        "after": item.after,
    }


def _source_row(item: SourceIn) -> dict[str, Any]:
    return {
        "id": item.id,
        "url": item.url,
        "title": item.title,
        "tier": item.tier,
        "published": item.published,
        "published_epoch": item.published_epoch,
        "published_epoch_end": item.published_epoch_end,
        "date_method": item.date_method,
        "date_confidence": item.date_confidence,
        "archive_url": item.archive_url,
        "fetched_at": item.fetched_at,
    }


def _outlet_id(name: str) -> str:
    return "outlet:" + " ".join(name.casefold().split())


def _chunks(rows: list[dict[str, Any]]) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(rows), _CHUNK):
        yield rows[start : start + _CHUNK]


def _rows(db: Any, query: str, params: dict[str, Any] | None) -> list[dict[str, Any]]:
    result = db.execute(query, params)
    data = result.data
    return [dict(row) for row in data]

"""HTTP API. The browser is served from the same origin, so CORS stays off."""

from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from cito.cases import CaseError, load_cases
from cito.config import Settings, get_settings
from cito.log import configure_logging, get_logger
from cito.pipeline import run_trace
from cito.present import chart_document, trace_document
from cito.store import Store
from cito.titles import ArticleInputError, parse_article, parse_phrase

log = get_logger("cito.api")
_suite_lock = threading.Lock()
_suite_running = False


class TraceIn(BaseModel):
    article: str
    phrase: str


def problem(status: int, title: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={"type": "about:blank", "title": title, "status": status, "detail": detail},
    )


class _Limiter:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self.hits[key]
        while bucket and now - bucket[0] > 60:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    current = settings or get_settings()
    app = FastAPI(title="cito", docs_url=None, redoc_url=None)
    app.state.settings = current
    app.state.store = Store(current.db_path)
    app.state.limiter = _Limiter(current.rate_limit_per_minute())
    app.state.article_locks = defaultdict(threading.Lock)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return problem(400, "Bad Request", "article and phrase are required")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        app.state.store.ping()
        return {"status": "ok"}

    @app.post("/api/traces", status_code=202)
    def create_trace(body: TraceIn, request: Request, background: BackgroundTasks) -> JSONResponse:
        client = request.client.host if request.client else "unknown"
        if not app.state.limiter.allow(client):
            return problem(429, "Too Many Requests", "rate limit exceeded")
        try:
            article = parse_article(body.article)
            phrase = parse_phrase(body.phrase)
        except ArticleInputError as exc:
            return problem(400, "Bad Request", str(exc))
        trace_id = uuid.uuid4().hex
        app.state.store.update_trace(
            trace_id,
            article=article,
            phrase=phrase,
            claim_id=None,
            status="queued",
            step="queued",
            progress=0,
        )
        background.add_task(_background_trace, app, trace_id, article, phrase)
        return JSONResponse(status_code=202, content={"trace_id": trace_id})

    @app.get("/api/traces/{trace_id}")
    def get_trace(trace_id: str) -> Response:
        row = app.state.store.trace_row(trace_id)
        if row is None:
            return problem(404, "Not Found", "trace not found")
        evidence = None
        if row.get("status") == "done" and isinstance(row.get("claim_id"), str):
            evidence = app.state.store.evidence(row["claim_id"])
        return JSONResponse(trace_document(row, evidence))

    @app.get("/api/traces/{trace_id}/graph")
    def get_graph(trace_id: str) -> Response:
        row = app.state.store.trace_row(trace_id)
        if row is None or not isinstance(row.get("claim_id"), str):
            return problem(404, "Not Found", "trace not found")
        return JSONResponse(_graph(app.state.store.evidence(row["claim_id"])))

    @app.get("/api/traces/{trace_id}/chart")
    def get_chart(trace_id: str) -> Response:
        row = app.state.store.trace_row(trace_id)
        if row is None or not isinstance(row.get("claim_id"), str):
            return problem(404, "Not Found", "trace not found")
        evidence = app.state.store.evidence(row["claim_id"])
        return JSONResponse(
            chart_document(evidence, str(row.get("article") or ""), str(row.get("phrase") or ""))
        )

    @app.get("/api/traces/{trace_id}/export.json")
    def export_trace(trace_id: str) -> Response:
        row = app.state.store.trace_row(trace_id)
        if row is None or not isinstance(row.get("claim_id"), str):
            return problem(404, "Not Found", "trace not found")
        evidence = app.state.store.evidence(row["claim_id"])
        payload = {
            "trace": trace_document(row, evidence),
            "chart": chart_document(
                evidence, str(row.get("article") or ""), str(row.get("phrase") or "")
            ),
            "graph": _graph(evidence),
        }
        return JSONResponse(payload)

    @app.get("/api/suite")
    def get_suite() -> JSONResponse:
        return JSONResponse(_suite_payload(app.state.settings, app.state.store))

    @app.post("/api/suite/run", status_code=202)
    def run_suite(background: BackgroundTasks) -> JSONResponse:
        global _suite_running
        with _suite_lock:
            if _suite_running:
                return problem(409, "Conflict", "a suite run is already in progress")
            _suite_running = True
        background.add_task(_background_suite, app)
        return JSONResponse(status_code=202, content={"status": "queued"})

    @app.get("/api/store")
    def download_store() -> Response:
        try:
            data = app.state.store.snapshot_bytes()
        except FileNotFoundError:
            return problem(404, "Not Found", "relate store has not been built")
        return Response(
            content=data,
            media_type="application/octet-stream",
            headers={"Content-Disposition": 'attachment; filename="cito.rl"'},
        )

    static = Path(__file__).resolve().parent / "static"
    if static.is_dir():

        @app.get("/")
        def index() -> FileResponse:
            return FileResponse(static / "index.html")

        @app.get("/{path:path}")
        def spa(path: str) -> Response:
            if path.startswith("api/") or path == "healthz":
                return problem(404, "Not Found", "not found")
            candidate = (static / path).resolve()
            if static.resolve() not in candidate.parents and candidate != static.resolve():
                return problem(404, "Not Found", "not found")
            if candidate.is_file():
                return FileResponse(candidate)
            index_file = static / "index.html"
            if index_file.is_file():
                return FileResponse(index_file)
            return problem(404, "Not Found", "frontend has not been built")

    return app


def _background_trace(app: FastAPI, trace_id: str, article: str, phrase: str) -> None:
    lock: threading.Lock = app.state.article_locks[article.casefold()]
    with lock:
        try:
            run_trace(
                app.state.settings,
                app.state.store,
                trace_id=trace_id,
                article=article,
                phrase=phrase,
            )
        except Exception as exc:
            log.error("trace_failed", trace_id=trace_id, error=type(exc).__name__)
            app.state.store.update_trace(
                trace_id,
                article=article,
                phrase=phrase,
                claim_id=None,
                status="error",
                step="error",
                progress=100,
                error=str(exc)[:500],
            )


def _background_suite(app: FastAPI) -> None:
    global _suite_running
    try:
        cases = load_cases(Path("cases"), app.state.settings.cache_dir)
        for case in cases:
            run_trace(
                app.state.settings,
                app.state.store,
                trace_id=case.id,
                article=case.article,
                phrase=case.phrase,
                case=case,
            )
    except Exception as exc:
        log.error("suite_failed", error=str(exc)[:300])
    finally:
        with _suite_lock:
            _suite_running = False


def _suite_payload(settings: Settings, store: Store) -> dict[str, Any]:
    try:
        cases = load_cases(Path("cases"), settings.cache_dir)
    except CaseError as exc:
        return {"running": _suite_running, "error": str(exc), "cases": [], "counts": {}}
    stored = {row["id"]: row for row in store.case_rows()}
    rows: list[dict[str, Any]] = []
    for case in cases:
        actual = stored.get(case.id, {}).get("actual")
        rows.append(
            {
                "id": case.id,
                "article": case.article,
                "phrase": case.phrase,
                "kind": case.kind,
                "expected": case.expected,
                "actual": actual,
                "passed": actual == case.expected if isinstance(actual, str) else None,
                "notes": case.notes,
                "trace_id": case.id,
            }
        )
    expected_loops = [row for row in rows if row["expected"] == "LOOP_SUSPECTED"]
    caught = [row for row in expected_loops if row["actual"] == "LOOP_SUSPECTED"]
    false_alarms = [
        row for row in rows if row["kind"] == "control" and row["actual"] == "LOOP_SUSPECTED"
    ]
    uncheckable = [row for row in rows if row["actual"] == "UNCHECKABLE"]
    ran = [row for row in rows if isinstance(row["actual"], str)]
    return {
        "running": _suite_running,
        "cases": rows,
        "counts": {
            "cases": len(rows),
            "loops_caught": len(caught) if ran else None,
            "loops_expected": len(expected_loops),
            "false_alarms": len(false_alarms) if ran else None,
            "uncheckable": len(uncheckable) if ran else None,
        },
    }


def _graph(evidence: dict[str, Any]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    for add in evidence.get("adds") or []:
        if not isinstance(add, dict):
            continue
        node_id = f"rev:{add.get('revid')}"
        nodes[node_id] = {"id": node_id, "labels": ["Revision"], "properties": add}
        edges.append(
            {
                "type": "ADDED",
                "start": node_id,
                "end": "claim",
                "properties": {"sourced": add.get("sourced")},
            }
        )
    nodes["claim"] = {"id": "claim", "labels": ["Claim"], "properties": {}}
    for source in evidence.get("sources") or []:
        if not isinstance(source, dict) or not isinstance(source.get("id"), str):
            continue
        node_id = f"src:{source['id']}"
        nodes[node_id] = {"id": node_id, "labels": ["Source"], "properties": source}
        if isinstance(source.get("rel"), str):
            edges.append(
                {
                    "type": source["rel"],
                    "start": node_id,
                    "end": "claim",
                    "properties": {"curated": source.get("curated")},
                }
            )
    for cite in evidence.get("cites") or []:
        if not isinstance(cite, dict):
            continue
        edges.append(
            {
                "type": "CITES",
                "start": f"rev:{cite.get('revid')}",
                "end": f"src:{cite.get('source_id')}",
                "properties": {},
            }
        )
    return {"nodes": list(nodes.values()), "edges": edges}


app = create_app()

"""cito trace, suite, serve, export, rebuild."""

from __future__ import annotations

import json
import shutil

import typer
import uvicorn

from cito.config import Settings, get_settings
from cito.log import configure_logging, get_logger
from cito.pipeline import rebuild, run_trace
from cito.present import chart_document, trace_document
from cito.store import Store
from cito.titles import ArticleInputError, parse_article, parse_phrase

app = typer.Typer(add_completion=False, no_args_is_help=True)
suite_app = typer.Typer(add_completion=False, no_args_is_help=True)
app.add_typer(suite_app, name="suite")
log = get_logger("cito.cli")


def _settings(offline: bool) -> Settings:
    settings = get_settings()
    if offline:
        settings = settings.model_copy(update={"offline": True})
    return settings


@app.command()
def trace(
    article: str,
    phrase: str,
    offline: bool = typer.Option(False, "--offline", help="Read only the response cache."),
) -> None:
    """Trace one Wikipedia claim and print the verdict."""
    configure_logging()
    try:
        title = parse_article(article)
        text = parse_phrase(phrase)
    except ArticleInputError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    settings = _settings(offline or get_settings().offline)
    store = Store(settings.db_path)
    from uuid import uuid4

    trace_id = uuid4().hex
    verdict = run_trace(settings, store, trace_id=trace_id, article=title, phrase=text)
    typer.echo(json.dumps({"trace_id": trace_id, "verdict": verdict}))


@suite_app.command("run")
def suite_run(
    offline: bool = typer.Option(False, "--offline", help="Read only the response cache."),
) -> None:
    """Run every curated case and print expected against actual."""
    configure_logging()
    settings = _settings(offline or get_settings().offline)
    store = Store(settings.db_path)
    results = rebuild(settings, store)
    typer.echo(json.dumps([{"id": case_id, "verdict": verdict} for case_id, verdict in results]))


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Serve the API and the built frontend."""
    configure_logging()
    uvicorn.run("cito.api:app", host=host, port=port, log_level="info")


@app.command()
def export(trace_id: str) -> None:
    """Print one trace as JSON."""
    settings = get_settings()
    store = Store(settings.db_path)
    row = store.trace_row(trace_id)
    if row is None or not isinstance(row.get("claim_id"), str):
        typer.echo("trace not found", err=True)
        raise typer.Exit(code=1)
    evidence = store.evidence(row["claim_id"])
    payload = {
        "trace": trace_document(row, evidence),
        "chart": chart_document(
            evidence, str(row.get("article") or ""), str(row.get("phrase") or "")
        ),
    }
    typer.echo(json.dumps(payload, indent=2))


@app.command()
def rebuild_store(
    offline: bool = typer.Option(True, "--offline/--online", help="Rebuild from the cache."),
) -> None:
    """Rebuild data/cito.rl from the cache and the case files."""
    configure_logging()
    settings = _settings(offline or get_settings().offline)
    target = settings.db_path
    # The temporary path has to end in .rl. Any other suffix is a directory store.
    temporary = target.with_name(f"{target.stem}.building{target.suffix}")
    for leftover in (temporary, target.with_suffix(".rl.building")):
        if leftover.is_dir():
            shutil.rmtree(leftover)
        elif leftover.exists():
            leftover.unlink()
    building = settings.model_copy(update={"db_path": temporary})
    store = Store(temporary)
    results = rebuild(building, store)
    temporary.replace(target)
    log.info("rebuilt", path=str(target), cases=len(results))
    typer.echo(json.dumps([{"id": case_id, "verdict": verdict} for case_id, verdict in results]))


# Typer uses the function name. The command the README documents is `cito rebuild`.
app.command(name="rebuild")(rebuild_store)


def main() -> None:
    app()


if __name__ == "__main__":
    main()

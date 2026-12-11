"""Each named query against a temporary single-file store. Rows are fixtures."""

from pathlib import Path

from cito.store import Bundle, CiteIn, RevisionIn, SourceIn, Store, TransitionIn


def _bundle(claim: str = "claim") -> Bundle:
    revisions = [
        RevisionIn(
            1, None, "2008-07-15T00:00:00Z", 1216080000, "editor", "add", 10, "2026-01-01T00:00:00Z"
        ),
        RevisionIn(
            2, 1, "2014-01-01T00:00:00Z", 1388534400, "editor", "cite", 20, "2026-01-01T00:00:00Z"
        ),
    ]
    return Bundle(
        trace_id="t",
        article_title="Fixture",
        pageid=1,
        phrase="fixture phrase",
        normalised="fixture phrase",
        claim_id=claim,
        case_id="fixture",
        case_expected="LOOP_SUSPECTED",
        case_kind="incident",
        revisions=revisions,
        transitions=[
            TransitionIn(1, "ADDED", False, "fixture phrase", None, None),
        ],
        sources=[
            SourceIn(
                id="src",
                url="https://example.com/story",
                title="Story",
                outlet="Example News",
                tier="press",
                published="2010-06-21",
                published_epoch=1277078400,
                published_epoch_end=1277164799,
                date_method="citation_template",
                date_confidence="medium",
                archive_url=None,
                fetched_at="2026-01-01T00:00:00Z",
                repeats=True,
                curated=True,
            )
        ],
        cites=[CiteIn(2, "src")],
        fetched_at="2026-01-01T00:00:00Z",
    )


def test_loop_clearing_and_echo(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.rl")
    store.write_bundle(_bundle())
    evidence = store.evidence("claim")
    assert evidence["loops"][0]["add_revid"] == 1
    assert evidence["loops"][0]["cite_revid"] == 2
    assert evidence["clearing"] == []
    assert evidence["echoes"] == []
    assert evidence["adds"][0]["sourced"] is False


def test_clearing_source_and_echo_without_a_cite(tmp_path: Path) -> None:
    bundle = _bundle(claim="clean")
    bundle.sources[0].published_epoch = 100
    bundle.sources[0].published_epoch_end = 200
    bundle.cites = []
    store = Store(tmp_path / "c.rl")
    store.write_bundle(bundle)
    evidence = store.evidence("clean")
    assert evidence["loops"] == []
    assert evidence["clearing"][0]["id"] == "src"
    assert evidence["echoes"][0]["id"] == "src"


def test_rewrite_drops_a_cite_that_is_gone(tmp_path: Path) -> None:
    store = Store(tmp_path / "rewrite.rl")
    store.write_bundle(_bundle())
    again = _bundle()
    again.cites = []
    again.sources[0].repeats = False
    store.write_bundle(again)
    evidence = store.evidence("claim")
    assert evidence["cites"] == []
    assert evidence["loops"] == []


def test_reopen_reads_the_same_row(tmp_path: Path) -> None:
    path = tmp_path / "reopen.rl"
    Store(path).write_bundle(_bundle())
    again = Store(path).evidence("claim")
    assert again["loops"][0]["source_title"] == "Story"

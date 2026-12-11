"""Verdicts follow the query rows only."""

from cito.verdict import decide


def test_loop_suspected() -> None:
    verdict = decide(
        {
            "missing": False,
            "adds": [{"epoch": 1, "sourced": False}],
            "loops": [{"t0": 1, "t1": 2, "t2": 3}],
            "clearing": [],
            "echoes": [],
            "cites": [{"source_id": "s"}],
            "sources": [
                {
                    "id": "s",
                    "epoch": 2,
                    "epoch_end": 3,
                    "rel": "REPEATS",
                    "tier": "press",
                    "outlet": "Paper",
                }
            ],
            "debunks": [],
        }
    )
    assert verdict.name == "LOOP_SUSPECTED"
    assert "no_source_before_t0" in verdict.reasons
    assert verdict.name != "proven"


def test_clean_beats_a_loop() -> None:
    verdict = decide(
        {
            "missing": False,
            "adds": [{"epoch": 100, "sourced": False}],
            "loops": [{"t0": 100}],
            "clearing": [{"id": "old"}],
            "echoes": [],
            "cites": [],
            "sources": [],
            "debunks": [],
        }
    )
    assert verdict.name == "CLEAN"
    assert verdict.reasons == ["source_predates_t0"]


def test_echo_and_uncheckable_and_unknown_date() -> None:
    echo = decide(
        {
            "missing": False,
            "adds": [{"epoch": 1, "sourced": False}],
            "loops": [],
            "clearing": [],
            "echoes": [{"id": "p"}],
            "cites": [],
            "sources": [{"id": "p", "rel": "REPEATS", "tier": "press", "outlet": "Paper"}],
            "debunks": [],
        }
    )
    assert echo.name == "ECHO_NO_LOOP"
    missing = decide(
        {
            "missing": True,
            "adds": [],
            "loops": [],
            "clearing": [],
            "echoes": [],
            "cites": [],
            "sources": [],
            "debunks": [],
        }
    )
    assert missing.name == "UNCHECKABLE"
    assert missing.reasons == ["article_missing_or_deleted"]
    unknown = decide(
        {
            "missing": False,
            "adds": [{"epoch": 1, "sourced": False}],
            "loops": [],
            "clearing": [],
            "echoes": [],
            "cites": [{"source_id": "s"}],
            "sources": [{"id": "s", "epoch": None, "epoch_end": None, "rel": "ASSERTS"}],
            "debunks": [],
        }
    )
    assert unknown.name == "INCONCLUSIVE"
    assert "source_date_unknown" in unknown.reasons


def test_years_until_debunk_needs_both_dates() -> None:
    undated = decide(
        {
            "missing": False,
            "adds": [{"epoch": 1_200_000_000, "sourced": False}],
            "loops": [],
            "clearing": [],
            "echoes": [{"id": "p"}],
            "cites": [],
            "sources": [],
            "debunks": [{"epoch": None, "confidence": "high"}],
        }
    )
    assert undated.counts["years_until_debunk"] is None

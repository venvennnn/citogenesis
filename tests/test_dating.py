"""Date priority. No network: the attempts are constructed in the test."""

from cito.dating import DateAttempt, _htmldate_grounded, parse_date_window, select_date


def test_full_day_has_a_closed_window() -> None:
    window = parse_date_window("21 June 2010")
    assert window is not None
    label, start, end = window
    assert label == "2010-06-21"
    assert end - start == 86399


def test_year_is_not_pinned_to_a_day() -> None:
    window = parse_date_window("2013")
    assert window is not None
    label, start, end = window
    assert label == "2013"
    assert end > start


def test_unknown_text_is_null() -> None:
    assert parse_date_window("n.d.") is None
    assert parse_date_window("") is None


def test_page_metadata_beats_template_and_wayback() -> None:
    chosen = select_date(
        [
            DateAttempt("wayback_cdx", "upper_bound", "2011-01-01", None, 100),
            DateAttempt("citation_template", "medium", "2010-06-21", 1, 2),
            DateAttempt("jsonld", "high", "2010-06-21", 1, 2),
        ]
    )
    assert chosen is not None
    assert chosen.method == "jsonld"


def test_htmldate_needs_the_year_in_the_document() -> None:
    assert _htmldate_grounded("<p>Coatimundi profile.</p>", "2008-05-24") is False
    assert _htmldate_grounded("<p>Published 21 June 2010.</p>", "2010-06-21") is True


def test_wayback_is_only_an_upper_bound() -> None:
    chosen = select_date([DateAttempt("wayback_cdx", "upper_bound", "2010-06-22", None, 99)])
    assert chosen is not None
    assert chosen.epoch_start is None
    assert chosen.epoch_end == 99

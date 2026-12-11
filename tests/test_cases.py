"""Case files reject a downstream work that cites nothing."""

from pathlib import Path

import pytest

from cito.cases import CaseError, load_cases

GOOD = """
id: sample
article: Example
phrase: "sample phrase"
expected: CLEAN
kind: control
downstream:
  - title: "A real book"
    publisher: "Example Press"
    tier: academic
    date: "1999"
    citation:
      url: null
      isbn: "9780000000002"
    cited_back_on_wikipedia: null
notes: "fixture, not a shipped case"
"""


def test_isbn_is_enough(tmp_path: Path) -> None:
    (tmp_path / "sample.yaml").write_text(GOOD, encoding="utf-8")
    cases = load_cases(tmp_path, tmp_path / "cache")
    assert cases[0].expected == "CLEAN"
    assert cases[0].downstream[0].citation.isbn == "9780000000002"


def test_missing_citation_is_rejected(tmp_path: Path) -> None:
    text = GOOD.replace('isbn: "9780000000002"', "isbn: null")
    (tmp_path / "bad.yaml").write_text(text, encoding="utf-8")
    with pytest.raises(CaseError):
        load_cases(tmp_path)


def test_cited_back_requires_a_cached_revision(tmp_path: Path) -> None:
    text = GOOD.replace("cited_back_on_wikipedia: null", "cited_back_on_wikipedia: true")
    (tmp_path / "sample.yaml").write_text(text, encoding="utf-8")
    cache = tmp_path / "cache"
    with pytest.raises(CaseError):
        load_cases(tmp_path, cache)
    wiki = cache / "wiki"
    wiki.mkdir(parents=True)
    (wiki / "hit.json").write_text('{"body": "isbn 9780000000002"}', encoding="utf-8")
    cases = load_cases(tmp_path, cache)
    assert cases[0].downstream[0].cited_back_on_wikipedia is True

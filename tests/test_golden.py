"""Offline golden suite: every shipped case matches the verdict Cypher returns."""

from pathlib import Path

from cito.cases import load_cases
from cito.config import get_settings
from cito.pipeline import rebuild
from cito.store import Store


def test_every_case_matches_expected(tmp_path: Path) -> None:
    settings = get_settings().model_copy(
        update={"offline": True, "db_path": tmp_path / "cito.rl"}
    )
    cases = load_cases(Path("cases"), settings.cache_dir)
    assert cases, "shipped cases are missing"
    store = Store(settings.db_path)
    results = dict(rebuild(settings, store))
    assert set(results) == {case.id for case in cases}
    for case in cases:
        assert results[case.id] == case.expected, case.id

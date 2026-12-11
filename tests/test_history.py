"""Synthetic revision histories. These booleans are fixtures, not Wikipedia data."""

from cito.history import earliest_true, transitions_from


def test_monotonic_hit_is_the_first_true() -> None:
    flags = [False, False, True, True, True]
    result = earliest_true(len(flags), lambda index: flags[index])
    assert result.index == 2
    assert [item.kind for item in result.transitions] == ["ADDED"]
    assert result.transitions[0].index == 2


def test_backward_scan_finds_an_earlier_blip_binary_search_missed() -> None:
    # A true at index 4 sits in a gap the monotonic binary search skips.
    flags = [False, False, False, False, True, False, False, False]
    result = earliest_true(len(flags), lambda index: flags[index])
    assert result.index == 4
    kinds = [(item.index, item.kind) for item in result.transitions]
    assert kinds == [(4, "ADDED"), (5, "REMOVED")]


def test_removed_then_readded() -> None:
    flags = [False, True, True, False, False, True, True]
    result = earliest_true(len(flags), lambda index: flags[index])
    assert result.index == 1
    assert [(item.index, item.kind) for item in result.transitions] == [
        (1, "ADDED"),
        (3, "REMOVED"),
        (5, "ADDED"),
    ]


def test_transitions_helper_on_a_fixture_list() -> None:
    assert [item.kind for item in transitions_from([False, True, False])] == ["ADDED", "REMOVED"]


def test_prefetch_windows_cover_the_gap() -> None:
    flags = [False, True, False, True]
    seen: list[tuple[int, int]] = []
    result = earliest_true(
        len(flags),
        lambda index: flags[index],
        prefetch=lambda start, end: seen.append((start, end)),
        window=2,
    )
    assert result.index == 1
    assert seen[0][0] == 0

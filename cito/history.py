"""Earliest-appearance search over an ordered revision list.

Presence is not monotonic: a binary search proposes a hit, then a backward
scan in windows of 50 revisions looks for any earlier appearance. When the
binary search finds nothing, the same windowed scan covers the whole range
so a short-lived insertion is not missed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

WINDOW = 50


@dataclass(frozen=True)
class Transition:
    index: int
    kind: Literal["ADDED", "REMOVED"]


@dataclass(frozen=True)
class SearchResult:
    index: int | None
    presence: list[bool | None]
    transitions: list[Transition]


def transitions_from(presence: Sequence[bool]) -> list[Transition]:
    """Add/remove edges. Index 0 turning true is an add. Synthetic lists only."""
    found: list[Transition] = []
    previous = False
    for index, flag in enumerate(presence):
        if flag and not previous:
            found.append(Transition(index=index, kind="ADDED"))
        elif previous and not flag:
            found.append(Transition(index=index, kind="REMOVED"))
        previous = flag
    return found


def earliest_true(
    count: int,
    predicate: Callable[[int], bool],
    *,
    start: int = 0,
    prefetch: Callable[[int, int], None] | None = None,
    window: int = WINDOW,
) -> SearchResult:
    """Return the earliest index in ``[start, count)`` where ``predicate`` is true.

    ``presence`` is aligned to ``0 .. count``. Indexes that were not scanned
    stay ``None``. Transitions cover only the scanned contiguous range.
    """
    if count < 0 or start < 0 or start > count:
        raise ValueError("invalid revision range")
    presence: list[bool | None] = [None] * count
    if start == count:
        return SearchResult(index=None, presence=presence, transitions=[])

    def seen(index: int) -> bool:
        flag = predicate(index)
        presence[index] = flag
        return flag

    found = _binary_search(start, count, seen)
    scan_end = count if found is None else found + 1
    _prefetch_windows(start, scan_end, prefetch, window)
    earliest: int | None = None
    for index in range(start, scan_end):
        flag = presence[index] if presence[index] is not None else seen(index)
        if flag and earliest is None:
            earliest = index
    scanned: list[bool] = []
    for index in range(start, scan_end):
        flag = presence[index]
        if flag is None:
            raise RuntimeError(f"revision {index} was not evaluated")
        scanned.append(flag)
    transitions = [
        Transition(index=item.index + start, kind=item.kind) for item in transitions_from(scanned)
    ]
    return SearchResult(index=earliest, presence=presence, transitions=transitions)


def _binary_search(start: int, count: int, predicate: Callable[[int], bool]) -> int | None:
    lo = start
    hi = count - 1
    found: int | None = None
    while lo <= hi:
        mid = (lo + hi) // 2
        if predicate(mid):
            found = mid
            hi = mid - 1
        else:
            lo = mid + 1
    return found


def _prefetch_windows(
    start: int,
    end: int,
    prefetch: Callable[[int, int], None] | None,
    window: int,
) -> None:
    if prefetch is None:
        return
    for cursor in range(start, end, window):
        prefetch(cursor, min(cursor + window, end))

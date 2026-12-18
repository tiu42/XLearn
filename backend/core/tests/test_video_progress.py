"""How much of a video counts as watched (UC-05 steps 3 and 8, 3a)."""

from __future__ import annotations

from xlearn_core.modules.learning.video_progress import (
    SEEK_TOLERANCE_MS,
    add_played,
    is_finished,
    merge,
)


def test_merge() -> None:
    assert merge([(5, 9), (0, 3), (3, 4), (8, 12), (20, 20)]) == [(0, 4), (5, 12)]


def test_a_part_played_twice_counts_once() -> None:
    first = add_played([], 0, [(0, 10_000)], duration_ms=60_000, free_seek=False)
    again = add_played(
        first.spans,
        first.furthest_ms,
        [(0, 10_000), (5_000, 10_000)],
        duration_ms=60_000,
        free_seek=False,
    )
    assert (again.watched_ms, again.furthest_ms, again.blocked) == (10_000, 10_000, False)


def test_skipping_ahead() -> None:
    known = [(0, 10_000)]
    late = 10_000 + SEEK_TOLERANCE_MS
    watched = add_played(
        known, 10_000, [(late, 15_000), (40_000, 50_000)], duration_ms=60_000, free_seek=False
    )
    # A little late is the player, far ahead is a skip.
    assert (watched.spans, watched.blocked) == ([(0, 10_000), (late, 15_000)], True)

    free = add_played(known, 10_000, [(40_000, 50_000)], duration_ms=60_000, free_seek=True)
    # Allowed, but the part skipped over still does not count.
    assert (free.spans, free.watched_ms, free.blocked) == (
        [(0, 10_000), (40_000, 50_000)],
        20_000,
        False,
    )


def test_spans_in_any_order() -> None:
    watched = add_played(
        [], 0, [(10_000, 20_000), (0, 10_000)], duration_ms=60_000, free_seek=False
    )
    assert (watched.spans, watched.blocked) == ([(0, 20_000)], False)


def test_nothing_past_the_end() -> None:
    watched = add_played([], 0, [(0, 90_000)], duration_ms=60_000, free_seek=False)
    assert (watched.watched_ms, watched.furthest_ms) == (60_000, 60_000)


def test_finished_at_90_percent() -> None:
    assert not is_finished(53_999, 60_000)
    assert is_finished(54_000, 60_000)
    assert not is_finished(0, 0)

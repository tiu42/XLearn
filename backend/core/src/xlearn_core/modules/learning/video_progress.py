"""How much of a video a learner has really played (UC-05 steps 3 and 8, 3a).

The parts played are kept as a set of ranges, so a part played twice, or a batch the
client sends twice, counts once. Skipping ahead adds no range, so it never counts as
watching, even where the instructor allows it.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

# A range may start this far past the furthest point reached: the player reports its
# position a little late, and a few hundred ms of buffering is not a skip.
SEEK_TOLERANCE_MS = 2_000
# Share of the video that must be played for the lesson to be finished (Q-07).
COMPLETE_SHARE = 0.9

Span = tuple[int, int]  # [start, end) in ms


def merge(spans: Iterable[Span]) -> list[Span]:
    """Sorted, without overlaps; touching spans become one."""
    merged: list[Span] = []
    for start, end in sorted(s for s in spans if s[0] < s[1]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def total(spans: Sequence[Span]) -> int:
    return sum(end - start for start, end in spans)


@dataclass(frozen=True)
class Watched:
    spans: list[Span]
    furthest_ms: int
    blocked: bool  # some span started past the furthest point and was left out

    @property
    def watched_ms(self) -> int:
        return total(self.spans)


def add_played(
    known: Sequence[Span],
    furthest_ms: int,
    played: Iterable[Span],
    *,
    duration_ms: int,
    free_seek: bool,
) -> Watched:
    """Adds the spans just played. Without ``free_seek`` a span must start where the learner
    has already been: one that starts further on can only come from skipping ahead."""
    spans, blocked = list(known), False
    for start, end in sorted(played):
        end = min(end, duration_ms)
        if start >= end:
            continue
        if not free_seek and start > furthest_ms + SEEK_TOLERANCE_MS:
            blocked = True
            continue
        spans = merge([*spans, (start, end)])
        furthest_ms = max(furthest_ms, end)
    return Watched(spans, furthest_ms, blocked)


def is_finished(watched_ms: int, duration_ms: int) -> bool:
    return duration_ms > 0 and watched_ms >= COMPLETE_SHARE * duration_ms

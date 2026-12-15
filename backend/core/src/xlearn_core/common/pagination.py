"""Cursor pagination (8.1): keyset over (rank asc, at desc, id desc).

``rank`` is a small integer the query computes (due state, search relevance), ``at``
a non-null timestamp and ``id`` the tie-breaker.
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any

from fastapi import Query
from sqlalchemy import ColumnElement, and_, or_

from xlearn_core.common.schemas import ApiModel
from xlearn_shared.problem import FieldError, ProblemError

CursorParam = Annotated[str | None, Query(max_length=200)]
LimitParam = Annotated[int, Query(ge=1, le=100)]
DEFAULT_LIMIT = 20


class PageInfo(ApiModel):
    next_cursor: str | None = None
    has_more: bool


@dataclass(frozen=True)
class Cursor:
    rank: int
    at: datetime
    id: uuid.UUID

    def encode(self) -> str:
        raw = json.dumps([self.rank, self.at.isoformat(), str(self.id)], separators=(",", ":"))
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, value: str) -> Cursor:
        try:
            rank, at, id_ = json.loads(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)))
            if not isinstance(rank, int) or abs(rank) > 1000:
                raise ValueError("rank")
            parsed = datetime.fromisoformat(at)
            if parsed.tzinfo is None:
                raise ValueError("at")
            return cls(rank=rank, at=parsed, id=uuid.UUID(id_))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProblemError(
                400,
                "VALIDATION_FAILED",
                "Dữ liệu không hợp lệ",
                errors=[FieldError(field="cursor", code="INVALID_CURSOR")],
            ) from exc


def after(
    cursor: Cursor, rank: ColumnElement[int], at: ColumnElement[Any], id_: ColumnElement[Any]
) -> ColumnElement[bool]:
    """Rows that come after ``cursor`` in the order rank asc, at desc, id desc."""
    return or_(
        rank > cursor.rank,
        and_(
            rank == cursor.rank,
            or_(at < cursor.at, and_(at == cursor.at, id_ < cursor.id)),
        ),
    )

"""Data access for the Users module."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.core import Department


async def list_departments(db: AsyncSession, *, include_inactive: bool) -> Sequence[Department]:
    """Flat, by name; parent_id gives the tree."""
    query = select(Department).order_by(Department.name, Department.id)
    if not include_inactive:
        query = query.where(Department.is_active)
    return (await db.scalars(query)).all()

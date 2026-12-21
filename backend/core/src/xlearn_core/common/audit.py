"""Audit log (ops.audit_logs): who did what, written in the same transaction as the change."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.ops import AuditLog
from xlearn_shared.ids import uuid7


def record(
    db: AsyncSession,
    actor_id: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """``action`` as in 7.10: enrollment.assign, enrollment.remove… Values must be JSON."""
    db.add(
        AuditLog(
            id=uuid7(),
            actor_user_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
        )
    )

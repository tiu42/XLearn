"""Request/response models for tag Users (openapi/paths/auth-users.yaml)."""

from __future__ import annotations

import uuid

from xlearn_core.common.schemas import ApiModel


class DepartmentOut(ApiModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    code: str
    name: str
    is_active: bool

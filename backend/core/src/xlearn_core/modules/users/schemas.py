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
    user_count: int  # active, in this department itself


class InstructorOut(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    # A training manager or an admin: may be made the owner of a course or an exam.
    can_own: bool

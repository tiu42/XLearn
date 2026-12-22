"""Request/response models for tag Auth, matching backend/openapi/paths/auth-users.yaml."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, EmailStr, Field

from xlearn_core.common.schemas import ApiModel

Role = Literal["LEARNER", "INSTRUCTOR", "TRAINING_MANAGER", "ADMIN"]


class LoginRequest(ApiModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=200)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False


class TokenResponse(ApiModel):
    access_token: str
    expires_in: int


class LoginResponse(TokenResponse):
    must_change_password: bool


class PasswordChange(ApiModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class Me(ApiModel):
    id: uuid.UUID
    display_name: str
    email: str
    employee_code: str | None
    department_id: uuid.UUID | None
    department_name: str | None
    job_title_id: uuid.UUID | None
    roles: list[Role]
    instructor_course_ids: list[uuid.UUID]
    ai_enabled: bool
    must_change_password: bool
    privacy_notice_accepted_at: datetime | None

"""SQLAlchemy models for schema core (7.2). The schema itself is owned by the
Alembic migrations in backend/db; these classes only map it."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from ipaddress import IPv4Address, IPv6Address
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import CITEXT, INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from xlearn_shared.db_base import Base


class UserStatus(enum.StrEnum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


class UserSource(enum.StrEnum):
    MANUAL = "MANUAL"
    IMPORT = "IMPORT"


class AppRole(enum.StrEnum):
    """Stored roles. LEARNER is implicit for every user and never stored (7.2)."""

    INSTRUCTOR = "INSTRUCTOR"
    # Owns courses and exams: creates them, invites instructors, assigns learners, publishes
    # (22/12/2026).
    TRAINING_MANAGER = "TRAINING_MANAGER"
    ADMIN = "ADMIN"


class LoginResult(enum.StrEnum):
    SUCCESS = "SUCCESS"
    WRONG_CREDENTIALS = "WRONG_CREDENTIALS"
    LOCKED = "LOCKED"
    DISABLED = "DISABLED"


def pg_enum(enum_cls: type[enum.Enum], name: str, schema: str = "core") -> Enum:
    return Enum(
        enum_cls,
        name=name,
        schema=schema,
        create_type=False,
        values_callable=lambda e: [m.value for m in e],
    )


IpAddress = IPv4Address | IPv6Address


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(200))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.departments.id"))
    head_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core.users.id", use_alter=True)
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class JobTitle(Base):
    __tablename__ = "job_titles"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    employee_code: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str] = mapped_column(CITEXT)
    full_name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.departments.id"))
    manager_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    job_title_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.job_titles.id"))
    password_hash: Mapped[str] = mapped_column(String(100))
    password_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default="true")
    status: Mapped[UserStatus] = mapped_column(
        pg_enum(UserStatus, "user_status"), server_default=UserStatus.ACTIVE.value
    )
    source: Mapped[UserSource] = mapped_column(pg_enum(UserSource, "user_source"))
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    disabled_reason: Mapped[str | None] = mapped_column(String(300))
    privacy_notice_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class UserRole(Base):
    __tablename__ = "user_roles"
    __table_args__ = {"schema": "core"}

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"), primary_key=True)
    role: Mapped[AppRole] = mapped_column(pg_enum(AppRole, "app_role"), primary_key=True)
    granted_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    refresh_token_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(String(100))
    remember_me: Mapped[bool] = mapped_column(Boolean, server_default="false")
    ip: Mapped[IpAddress | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(500))


class LoginEvent(Base):
    __tablename__ = "login_events"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, server_default=func.now()
    )
    email: Mapped[str] = mapped_column(CITEXT)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    result: Mapped[LoginResult] = mapped_column(pg_enum(LoginResult, "login_result"))
    ip: Mapped[IpAddress | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(500))


class UserGroupType(enum.StrEnum):
    STATIC = "STATIC"
    DYNAMIC = "DYNAMIC"


class UserGroup(Base):
    """UC-22 step 5. A DYNAMIC group's members are computed from ``criteria`` when read:
    {departmentIds[], includeSubDepartments, jobTitleIds[]}."""

    __tablename__ = "user_groups"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(500))
    type: Mapped[UserGroupType] = mapped_column(pg_enum(UserGroupType, "user_group_type"))
    criteria: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))


class UserGroupMember(Base):
    __tablename__ = "user_group_members"
    __table_args__ = {"schema": "core"}

    group_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.user_groups.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"), primary_key=True)
    added_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id"))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

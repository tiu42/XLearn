"""Request/response models for tag Users (openapi/paths/auth-users.yaml)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, EmailStr, Field, StringConstraints

from xlearn_core.common.db.models.core import UserGroupType, UserStatus
from xlearn_core.common.pagination import PageInfo
from xlearn_core.common.schemas import ApiModel, storable


class DepartmentOut(ApiModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    code: str
    name: str
    is_active: bool
    user_count: int  # active, in this department itself
    child_count: int = 0  # departments right below it, stopped ones included


class InstructorOut(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    department_name: str | None
    # A training manager or an admin: may be made the owner of a course or an exam.
    can_own: bool


# --- UC-22: managing users (Admin) -------------------------------------------------------


class StoredRole(enum.StrEnum):
    """Roles an admin gives; LEARNER is everyone's and never stored (7.2)."""

    INSTRUCTOR = "INSTRUCTOR"
    TRAINING_MANAGER = "TRAINING_MANAGER"
    ADMIN = "ADMIN"


class RoleFilter(enum.StrEnum):
    LEARNER = "LEARNER"  # no stored role
    INSTRUCTOR = "INSTRUCTOR"
    TRAINING_MANAGER = "TRAINING_MANAGER"
    ADMIN = "ADMIN"


class MissingFilter(enum.StrEnum):
    """Accounts an admin may have to look after (home page of the Admin space)."""

    DEPARTMENT = "DEPARTMENT"
    LOGIN = "LOGIN"  # never signed in


FullName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(storable),
]
EmployeeCode = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=30),
    AfterValidator(storable),
]
Email = Annotated[EmailStr, StringConstraints(max_length=200)]


class JobTitleOut(ApiModel):
    id: uuid.UUID
    code: str
    name: str
    is_active: bool
    user_count: int  # active accounts with this job title


class AdminUserRow(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    employee_code: str | None
    department_id: uuid.UUID | None
    department_name: str | None
    job_title_id: uuid.UUID | None
    job_title_name: str | None
    roles: list[StoredRole]
    status: UserStatus
    last_login_at: datetime | None
    created_at: datetime


class UserCounts(ApiModel):
    all: int
    active: int
    disabled: int
    no_department: int  # active accounts without a department


class AdminUsersPage(ApiModel):
    items: list[AdminUserRow]
    page: PageInfo
    total_count: int
    counts: UserCounts


class UserLearning(ApiModel):
    active: int  # enrollments ACTIVE
    active_assigned: int
    completed: int
    overdue: int
    certificates: int  # valid ones


class AdminUser(AdminUserRow):
    must_change_password: bool
    password_changed_at: datetime
    disabled_at: datetime | None
    disabled_reason: str | None
    active_sessions: int
    learning: UserLearning


class UserCreate(ApiModel):
    full_name: FullName
    email: Email
    employee_code: EmployeeCode | None = None
    department_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None
    password: str = Field(min_length=1, max_length=128)
    roles: list[StoredRole] = Field(default_factory=list, max_length=3)


class UserUpdate(ApiModel):
    """Only the fields sent change; null clears the optional ones."""

    full_name: FullName | None = None
    email: Email | None = None
    employee_code: EmployeeCode | None = None
    department_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None


class UserRolesInput(ApiModel):
    roles: list[StoredRole] = Field(max_length=3)


class UserDisableInput(ApiModel):
    reason: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
        AfterValidator(storable),
    ]


class PasswordResetInput(ApiModel):
    password: str = Field(min_length=1, max_length=128)


# --- UC-22 2a: importing users from Excel ----------------------------------------------

MAX_IMPORT_ROWS = 5000
_Cell = Annotated[str | None, StringConstraints(max_length=500)]


class ImportAction(enum.StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DISABLE = "DISABLE"
    UNCHANGED = "UNCHANGED"
    ERROR = "ERROR"


class UserImportRowInput(ApiModel):
    """One row of the file as read in the browser: raw cells, checked by the server."""

    row_no: int = Field(ge=1, le=1_000_000)
    full_name: _Cell = None
    email: _Cell = None
    employee_code: _Cell = None
    department_code: _Cell = None
    job_title_code: _Cell = None
    roles: _Cell = None
    status: _Cell = None
    password: Annotated[str | None, StringConstraints(max_length=200)] = None


class UserImportInput(ApiModel):
    file_name: Annotated[str | None, StringConstraints(max_length=300)] = None
    rows: list[UserImportRowInput] = Field(min_length=1, max_length=MAX_IMPORT_ROWS)


class ImportCounts(ApiModel):
    create: int
    update: int
    disable: int
    unchanged: int
    error: int


class UserImportPreviewRow(ApiModel):
    row_no: int
    email: str
    full_name: str
    action: ImportAction
    changes: list[str]
    error: str | None
    user_id: uuid.UUID | None


class UserImportPreview(ApiModel):
    rows: list[UserImportPreviewRow]
    counts: ImportCounts


# --- UC-22 step 1: departments and job titles --------------------------------------------

OrgCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$"
    ),
]
OrgName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(storable),
]


class DepartmentCreate(ApiModel):
    code: OrgCode
    name: OrgName
    parent_id: uuid.UUID | None = None


class DepartmentUpdate(ApiModel):
    code: OrgCode | None = None
    name: OrgName | None = None
    parent_id: uuid.UUID | None = None
    is_active: bool | None = None


class JobTitleCreate(ApiModel):
    code: OrgCode
    name: OrgName


class JobTitleUpdate(ApiModel):
    code: OrgCode | None = None
    name: OrgName | None = None
    is_active: bool | None = None


# --- UC-22 step 5: user groups ------------------------------------------------------------

MAX_GROUP_IDENTIFIERS = 5000


class GroupCriteria(ApiModel):
    """DYNAMIC only: AND between the lists, OR inside one (5a)."""

    department_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    include_sub_departments: bool = True
    job_title_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)


class GroupUsage(ApiModel):
    courses: int  # courses with an active assignment of the group
    exams: int  # exams with the group among their candidates


class UserGroupRow(ApiModel):
    id: uuid.UUID
    name: str
    description: str | None
    type: UserGroupType
    criteria: GroupCriteria | None
    member_count: int
    usage: GroupUsage
    updated_at: datetime


class GroupUseItem(ApiModel):
    kind: str  # COURSE | EXAM
    id: uuid.UUID
    title: str


class UserGroupDetail(UserGroupRow):
    used_by: list[GroupUseItem]


GroupNameStr = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    AfterValidator(storable),
]
GroupDescription = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=500),
    AfterValidator(storable),
]


class UserGroupCreate(ApiModel):
    name: GroupNameStr
    description: GroupDescription | None = None
    type: UserGroupType
    criteria: GroupCriteria | None = None


class UserGroupUpdate(ApiModel):
    name: GroupNameStr | None = None
    description: GroupDescription | None = None
    criteria: GroupCriteria | None = None


class GroupMember(ApiModel):
    id: uuid.UUID
    full_name: str
    email: str
    employee_code: str | None
    department_name: str | None
    job_title_name: str | None


class GroupMembersPage(ApiModel):
    items: list[GroupMember]
    page: PageInfo
    total_count: int


class GroupMembersChange(ApiModel):
    """STATIC only. ``add``: user ids, emails or employee codes (from a search or an Excel
    list, 5b); ``remove``: user ids."""

    add: list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]] = Field(
        default_factory=list, max_length=MAX_GROUP_IDENTIFIERS
    )
    remove: list[uuid.UUID] = Field(default_factory=list, max_length=MAX_GROUP_IDENTIFIERS)


class GroupMembersResult(ApiModel):
    added: int
    already_in: int
    removed: int
    not_found: list[str]  # identifiers that match no active account

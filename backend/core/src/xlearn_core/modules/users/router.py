"""Tag Users: departments, job titles and instructors for the other spaces, and managing
accounts (UC-22, Admin)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.common.course_queries import clean_query
from xlearn_core.common.db.models.core import UserGroupType, UserStatus
from xlearn_core.common.db.session import get_session
from xlearn_core.common.pagination import DEFAULT_LIMIT, CursorParam, LimitParam
from xlearn_core.common.redis import get_redis
from xlearn_core.modules.users import accounts, groups, imports, organisation, service
from xlearn_core.modules.users.schemas import (
    AdminUser,
    AdminUsersPage,
    DepartmentCreate,
    DepartmentOut,
    DepartmentUpdate,
    GroupMembersChange,
    GroupMembersPage,
    GroupMembersResult,
    ImportCounts,
    InstructorOut,
    JobTitleCreate,
    JobTitleOut,
    JobTitleUpdate,
    MissingFilter,
    PasswordResetInput,
    RoleFilter,
    UserCreate,
    UserDisableInput,
    UserGroupCreate,
    UserGroupDetail,
    UserGroupRow,
    UserGroupUpdate,
    UserImportInput,
    UserImportPreview,
    UserRolesInput,
    UserUpdate,
)

router = APIRouter(tags=["Users"])

Db = Annotated[AsyncSession, Depends(get_session)]
Admin = Annotated[CurrentUser, Depends(require_roles("ADMIN"))]
UserId = Annotated[uuid.UUID, Path(alias="userId")]


@router.get("/departments", operation_id="listDepartments", response_model=list[DepartmentOut])
async def list_departments(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Db,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
) -> list[DepartmentOut]:
    return await service.list_departments(db, include_inactive=include_inactive)


@router.get("/job-titles", operation_id="listJobTitles", response_model=list[JobTitleOut])
async def list_job_titles(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Db,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
) -> list[JobTitleOut]:
    return await service.list_job_titles(db, include_inactive=include_inactive)


@router.get("/instructors", operation_id="listInstructors", response_model=list[InstructorOut])
async def list_instructors(
    _: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    limit: LimitParam = DEFAULT_LIMIT,
) -> list[InstructorOut]:
    return await service.list_instructors(db, clean_query(q), limit=limit)


@router.get("/users", operation_id="listUsers", response_model=AdminUsersPage)
async def list_users(
    _: Admin,
    db: Db,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
    department_id: Annotated[uuid.UUID | None, Query(alias="departmentId")] = None,
    job_title_id: Annotated[uuid.UUID | None, Query(alias="jobTitleId")] = None,
    role: RoleFilter | None = None,
    status: UserStatus | None = None,
    missing: MissingFilter | None = None,
) -> AdminUsersPage:
    flt = accounts.UsersFilter(
        q=clean_query(q),
        department_id=department_id,
        job_title_id=job_title_id,
        role=role,
        status=status,
        missing=missing,
    )
    return await accounts.list_users(db, flt, cursor=cursor, limit=limit)


@router.post("/users", operation_id="createUser", response_model=AdminUser, status_code=201)
async def create_user(user: Admin, db: Db, body: UserCreate) -> AdminUser:
    return await accounts.create_user(db, user.user_id, body)


@router.get("/users/{userId}", operation_id="getUser", response_model=AdminUser)
async def get_user(_: Admin, db: Db, user_id: UserId) -> AdminUser:
    return await accounts.get_user(db, user_id)


@router.patch("/users/{userId}", operation_id="updateUser", response_model=AdminUser)
async def update_user(user: Admin, db: Db, user_id: UserId, body: UserUpdate) -> AdminUser:
    return await accounts.update_user(db, user.user_id, user_id, body)


@router.put("/users/{userId}/roles", operation_id="setUserRoles", response_model=AdminUser)
async def set_user_roles(user: Admin, db: Db, user_id: UserId, body: UserRolesInput) -> AdminUser:
    return await accounts.set_roles(db, user.user_id, user_id, body.roles)


@router.post("/users/{userId}/disable", operation_id="disableUser", response_model=AdminUser)
async def disable_user(user: Admin, db: Db, user_id: UserId, body: UserDisableInput) -> AdminUser:
    return await accounts.disable_user(db, user.user_id, user_id, body.reason)


@router.post("/users/{userId}/enable", operation_id="enableUser", response_model=AdminUser)
async def enable_user(user: Admin, db: Db, user_id: UserId) -> AdminUser:
    return await accounts.enable_user(db, user.user_id, user_id)


@router.post("/users/{userId}/password-reset", operation_id="resetUserPassword", status_code=204)
async def reset_user_password(
    user: Admin,
    db: Db,
    redis: Annotated[Redis, Depends(get_redis)],
    user_id: UserId,
    body: PasswordResetInput,
) -> None:
    await accounts.reset_password(db, redis, user.user_id, user_id, body.password)


@router.post(
    "/user-imports/preview", operation_id="previewUserImport", response_model=UserImportPreview
)
async def preview_user_import(_: Admin, db: Db, body: UserImportInput) -> UserImportPreview:
    return await imports.preview(db, body)


@router.post("/user-imports", operation_id="applyUserImport", response_model=ImportCounts)
async def apply_user_import(user: Admin, db: Db, body: UserImportInput) -> ImportCounts:
    return await imports.apply(db, user.user_id, body, file_name=body.file_name)


DepartmentId = Annotated[uuid.UUID, Path(alias="departmentId")]
JobTitleId = Annotated[uuid.UUID, Path(alias="jobTitleId")]


@router.post(
    "/departments", operation_id="createDepartment", response_model=DepartmentOut, status_code=201
)
async def create_department(user: Admin, db: Db, body: DepartmentCreate) -> DepartmentOut:
    return await organisation.create_department(db, user.user_id, body)


@router.patch(
    "/departments/{departmentId}", operation_id="updateDepartment", response_model=DepartmentOut
)
async def update_department(
    user: Admin, db: Db, department_id: DepartmentId, body: DepartmentUpdate
) -> DepartmentOut:
    return await organisation.update_department(db, user.user_id, department_id, body)


@router.post(
    "/job-titles", operation_id="createJobTitle", response_model=JobTitleOut, status_code=201
)
async def create_job_title(user: Admin, db: Db, body: JobTitleCreate) -> JobTitleOut:
    return await organisation.create_job_title(db, user.user_id, body)


@router.patch("/job-titles/{jobTitleId}", operation_id="updateJobTitle", response_model=JobTitleOut)
async def update_job_title(
    user: Admin, db: Db, job_title_id: JobTitleId, body: JobTitleUpdate
) -> JobTitleOut:
    return await organisation.update_job_title(db, user.user_id, job_title_id, body)


GroupId = Annotated[uuid.UUID, Path(alias="groupId")]
Instructor = Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))]


@router.get("/user-groups", operation_id="listUserGroups", response_model=list[UserGroupRow])
async def list_user_groups(
    _: Instructor,
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    type: UserGroupType | None = None,  # noqa: A002 — the API's query name
) -> list[UserGroupRow]:
    return await groups.list_groups(db, clean_query(q), type)


@router.post(
    "/user-groups", operation_id="createUserGroup", response_model=UserGroupDetail, status_code=201
)
async def create_user_group(user: Admin, db: Db, body: UserGroupCreate) -> UserGroupDetail:
    return await groups.create_group(db, user.user_id, body)


@router.get("/user-groups/{groupId}", operation_id="getUserGroup", response_model=UserGroupDetail)
async def get_user_group(_: Instructor, db: Db, group_id: GroupId) -> UserGroupDetail:
    return await groups.get_group(db, group_id)


@router.patch(
    "/user-groups/{groupId}", operation_id="updateUserGroup", response_model=UserGroupDetail
)
async def update_user_group(
    user: Admin, db: Db, group_id: GroupId, body: UserGroupUpdate
) -> UserGroupDetail:
    return await groups.update_group(db, user.user_id, group_id, body)


@router.delete("/user-groups/{groupId}", operation_id="deleteUserGroup", status_code=204)
async def delete_user_group(user: Admin, db: Db, group_id: GroupId) -> None:
    await groups.delete_group(db, user.user_id, group_id)


@router.get(
    "/user-groups/{groupId}/members",
    operation_id="listUserGroupMembers",
    response_model=GroupMembersPage,
)
async def list_user_group_members(
    _: Instructor,
    db: Db,
    group_id: GroupId,
    cursor: CursorParam = None,
    limit: LimitParam = DEFAULT_LIMIT,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> GroupMembersPage:
    return await groups.list_members(db, group_id, clean_query(q), cursor=cursor, limit=limit)


@router.post(
    "/user-groups/{groupId}/members",
    operation_id="changeUserGroupMembers",
    response_model=GroupMembersResult,
)
async def change_user_group_members(
    user: Admin, db: Db, group_id: GroupId, body: GroupMembersChange
) -> GroupMembersResult:
    return await groups.change_members(db, user.user_id, group_id, body)

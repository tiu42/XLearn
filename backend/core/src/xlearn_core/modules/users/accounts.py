"""Managing accounts (UC-22, Admin): list, create, edit, roles, disable, password reset.

Every change is written to the audit log in the same transaction. Disabling an account or
resetting its password revokes every session (8.2); taking a role away does too, so the role
stops at the next call (UC-22 postcondition). An added role arrives at the next token refresh.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy import ColumnElement, and_, delete, exists, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, standing_assignments
from xlearn_core.common.course_queries import plain_search
from xlearn_core.common.db.models.core import (
    AppRole,
    Department,
    JobTitle,
    User,
    UserRole,
    UserSession,
    UserSource,
    UserStatus,
)
from xlearn_core.common.db.models.learning import (
    Certificate,
    CertificateStatus,
    Enrollment,
    EnrollmentStatus,
    EnrollmentType,
)
from xlearn_core.common.due import today_in_vietnam
from xlearn_core.common.pagination import Cursor, PageInfo, after
from xlearn_core.modules.auth import login_lock, passwords
from xlearn_core.modules.auth.repository import revoke_all_sessions
from xlearn_core.modules.users.schemas import (
    AdminUser,
    AdminUserRow,
    AdminUsersPage,
    MissingFilter,
    RoleFilter,
    StoredRole,
    UserCounts,
    UserCreate,
    UserLearning,
    UserUpdate,
)
from xlearn_core.settings import get_settings
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import FieldError, ProblemError


def not_found() -> ProblemError:
    return ProblemError(404, "NOT_FOUND", "Không tìm thấy người dùng")


@dataclass(frozen=True)
class UsersFilter:
    q: str | None = None
    department_id: uuid.UUID | None = None
    job_title_id: uuid.UUID | None = None
    role: RoleFilter | None = None
    status: UserStatus | None = None
    missing: MissingFilter | None = None


def _has_role(role: str) -> ColumnElement[bool]:
    return exists().where(UserRole.user_id == User.id, UserRole.role == AppRole(role))


def _filters(flt: UsersFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if flt.q:
        conditions.append(plain_search(flt.q, User.full_name, User.email, User.employee_code))
    if flt.department_id:
        conditions.append(User.department_id == flt.department_id)
    if flt.job_title_id:
        conditions.append(User.job_title_id == flt.job_title_id)
    if flt.role == RoleFilter.LEARNER:
        conditions.append(~exists().where(UserRole.user_id == User.id))
    elif flt.role:
        conditions.append(_has_role(flt.role.value))
    if flt.missing == MissingFilter.DEPARTMENT:
        conditions.append(User.department_id.is_(None))
    elif flt.missing == MissingFilter.LOGIN:
        conditions.append(User.last_login_at.is_(None))
    return conditions


async def roles_of(
    db: AsyncSession, user_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[StoredRole]]:
    ids = list(user_ids)
    out: dict[uuid.UUID, list[StoredRole]] = {i: [] for i in ids}
    if not ids:
        return out
    order = {r: n for n, r in enumerate(StoredRole)}
    for user_id, role in await db.execute(
        select(UserRole.user_id, UserRole.role).where(UserRole.user_id.in_(ids))
    ):
        out[user_id].append(StoredRole(role.value))
    for roles in out.values():
        roles.sort(key=order.__getitem__)
    return out


def _row(
    user: User, department: str | None, job_title: str | None, roles: list[StoredRole]
) -> AdminUserRow:
    return AdminUserRow(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        employee_code=user.employee_code,
        department_id=user.department_id,
        department_name=department,
        job_title_id=user.job_title_id,
        job_title_name=job_title,
        roles=roles,
        status=user.status,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


async def list_users(
    db: AsyncSession, flt: UsersFilter, *, cursor: str | None, limit: int
) -> AdminUsersPage:
    """Newest account first. The counts ignore ``flt.status``, for the cards."""
    conditions = _filters(flt)
    grouped = (
        select(
            func.count().label("all"),
            func.count().filter(User.status == UserStatus.ACTIVE).label("active"),
            func.count()
            .filter(User.status == UserStatus.ACTIVE, User.department_id.is_(None))
            .label("no_department"),
        )
        .select_from(User)
        .where(*conditions)
    )
    counted = (await db.execute(grouped)).one()

    query = (
        select(User, Department.name, JobTitle.name)
        .outerjoin(Department, Department.id == User.department_id)
        .outerjoin(JobTitle, JobTitle.id == User.job_title_id)
        .where(*conditions)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit + 1)
    )
    if flt.status:
        query = query.where(User.status == flt.status)
    if cursor:
        query = query.where(
            after(
                Cursor.decode(cursor),
                literal(0),
                User.__table__.c.created_at,
                User.__table__.c.id,
            )
        )
    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    roles = await roles_of(db, (u.id for u, _, _ in rows))
    last = rows[-1][0] if rows else None
    counts = UserCounts(
        all=counted.all,
        active=counted.active,
        disabled=counted.all - counted.active,
        no_department=counted.no_department,
    )
    total = {
        None: counts.all,
        UserStatus.ACTIVE: counts.active,
        UserStatus.DISABLED: counts.disabled,
    }[flt.status]
    return AdminUsersPage(
        items=[_row(u, d, j, roles[u.id]) for u, d, j in rows],
        page=PageInfo(
            next_cursor=Cursor(0, last.created_at, last.id).encode() if has_more and last else None,
            has_more=has_more,
        ),
        total_count=total,
        counts=counts,
    )


async def _user(db: AsyncSession, user_id: uuid.UUID, *, lock: bool = False) -> User:
    query = select(User).where(User.id == user_id)
    if lock:
        query = query.with_for_update()
    user = await db.scalar(query)
    if user is None:
        raise not_found()
    return user


async def get_user(db: AsyncSession, user_id: uuid.UUID) -> AdminUser:
    user = await _user(db, user_id)
    department = (
        await db.scalar(select(Department.name).where(Department.id == user.department_id))
        if user.department_id
        else None
    )
    job_title = (
        await db.scalar(select(JobTitle.name).where(JobTitle.id == user.job_title_id))
        if user.job_title_id
        else None
    )
    roles = (await roles_of(db, [user.id]))[user.id]
    now = datetime.now(UTC)
    sessions = await db.scalar(
        select(func.count()).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    active = Enrollment.status == EnrollmentStatus.ACTIVE
    learning = (
        await db.execute(
            select(
                func.count().filter(active),
                func.count().filter(active, Enrollment.type == EnrollmentType.ASSIGNED),
                func.count().filter(Enrollment.status == EnrollmentStatus.COMPLETED),
                func.count().filter(active, Enrollment.due_date < today_in_vietnam()),
            ).where(Enrollment.user_id == user.id)
        )
    ).one()
    certificates = await db.scalar(
        select(func.count()).where(
            Certificate.user_id == user.id, Certificate.status == CertificateStatus.VALID
        )
    )
    row = _row(user, department, job_title, roles)
    return AdminUser(
        **row.model_dump(),
        must_change_password=user.must_change_password,
        password_changed_at=user.password_changed_at,
        disabled_at=user.disabled_at,
        disabled_reason=user.disabled_reason,
        active_sessions=sessions or 0,
        learning=UserLearning(
            active=learning[0],
            active_assigned=learning[1],
            completed=learning[2],
            overdue=learning[3],
            certificates=certificates or 0,
        ),
    )


# --- Checks shared with the Excel import -------------------------------------------------


async def email_taken(db: AsyncSession, email: str, *, other_than: uuid.UUID | None) -> bool:
    query = select(User.id).where(User.email == email)
    if other_than:
        query = query.where(User.id != other_than)
    return (await db.scalar(query)) is not None


async def employee_code_taken(db: AsyncSession, code: str, *, other_than: uuid.UUID | None) -> bool:
    query = select(User.id).where(func.upper(User.employee_code) == code.upper())
    if other_than:
        query = query.where(User.id != other_than)
    return (await db.scalar(query)) is not None


def _conflict(code: str, field: str, title: str) -> ProblemError:
    return ProblemError(409, code, title, errors=[FieldError(field=field, code=code)])


async def _check_unique(
    db: AsyncSession, email: str | None, employee_code: str | None, user_id: uuid.UUID | None
) -> None:
    if email and await email_taken(db, email, other_than=user_id):
        raise _conflict("EMAIL_TAKEN", "email", "Email đã được dùng cho tài khoản khác")
    if employee_code and await employee_code_taken(db, employee_code, other_than=user_id):
        raise _conflict(
            "EMPLOYEE_CODE_TAKEN", "employeeCode", "Mã nhân viên đã được dùng cho tài khoản khác"
        )


async def _check_refs(
    db: AsyncSession, department_id: uuid.UUID | None, job_title_id: uuid.UUID | None
) -> None:
    """Only active departments and job titles can be given (a stopped one stays on whoever
    still has it)."""
    if department_id and not await db.scalar(
        select(Department.id).where(Department.id == department_id, Department.is_active)
    ):
        raise ProblemError(
            422,
            "UNKNOWN_DEPARTMENT",
            "Phòng ban không tồn tại hoặc đã ngưng dùng",
            errors=[FieldError(field="departmentId", code="UNKNOWN_DEPARTMENT")],
        )
    if job_title_id and not await db.scalar(
        select(JobTitle.id).where(JobTitle.id == job_title_id, JobTitle.is_active)
    ):
        raise ProblemError(
            422,
            "UNKNOWN_JOB_TITLE",
            "Chức danh không tồn tại hoặc đã ngưng dùng",
            errors=[FieldError(field="jobTitleId", code="UNKNOWN_JOB_TITLE")],
        )


def check_password(password: str, email: str) -> None:
    errors = passwords.password_problems(password, email=email)
    if errors:
        for e in errors:
            e.field = "password"
        raise ProblemError(
            422,
            "WEAK_PASSWORD",
            "Mật khẩu chưa đạt yêu cầu",
            detail=errors[0].message,
            errors=errors,
        )


def hash_password(password: str) -> str:
    return passwords.hash_password(password, rounds=get_settings().bcrypt_rounds)


# --- Changes -------------------------------------------------------------------------------


def _snapshot(user: User) -> dict[str, object]:
    return {
        "fullName": user.full_name,
        "email": user.email,
        "employeeCode": user.employee_code,
        "departmentId": str(user.department_id) if user.department_id else None,
        "jobTitleId": str(user.job_title_id) if user.job_title_id else None,
    }


def add_user(
    db: AsyncSession,
    *,
    full_name: str,
    email: str,
    employee_code: str | None,
    department_id: uuid.UUID | None,
    job_title_id: uuid.UUID | None,
    password_hash: str,
    roles: Iterable[StoredRole],
    source: UserSource,
    actor_id: uuid.UUID,
) -> User:
    user = User(
        id=uuid7(),
        full_name=full_name,
        email=email,
        employee_code=employee_code,
        department_id=department_id,
        job_title_id=job_title_id,
        password_hash=password_hash,
        must_change_password=True,
        source=source,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    for role in set(roles):
        db.add(UserRole(user_id=user.id, role=AppRole(role.value), granted_by=actor_id))
    return user


async def create_user(db: AsyncSession, actor_id: uuid.UUID, body: UserCreate) -> AdminUser:
    email = str(body.email).lower()
    code = body.employee_code.upper() if body.employee_code else None
    await _check_unique(db, email, code, None)
    await _check_refs(db, body.department_id, body.job_title_id)
    check_password(body.password, email)
    user = add_user(
        db,
        full_name=body.full_name,
        email=email,
        employee_code=code,
        department_id=body.department_id,
        job_title_id=body.job_title_id,
        password_hash=hash_password(body.password),
        roles=body.roles,
        source=UserSource.MANUAL,
        actor_id=actor_id,
    )
    await db.flush()
    audit.record(
        db,
        actor_id,
        "user.create",
        "user",
        user.id,
        after={**_snapshot(user), "roles": sorted(r.value for r in set(body.roles))},
    )
    await standing_assignments.apply_to(db, [user.id], actor_id)
    await db.commit()
    return await get_user(db, user.id)


async def update_user(
    db: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, body: UserUpdate
) -> AdminUser:
    user = await _user(db, user_id, lock=True)
    sent = body.model_fields_set
    before = _snapshot(user)
    if "full_name" in sent:
        if body.full_name is None:
            raise ProblemError(
                400,
                "VALIDATION_FAILED",
                "Dữ liệu không hợp lệ",
                errors=[FieldError(field="fullName", code="REQUIRED")],
            )
        user.full_name = body.full_name
    if "email" in sent:
        if body.email is None:
            raise ProblemError(
                400,
                "VALIDATION_FAILED",
                "Dữ liệu không hợp lệ",
                errors=[FieldError(field="email", code="REQUIRED")],
            )
        email = str(body.email).lower()
        await _check_unique(db, email, None, user.id)
        user.email = email
    if "employee_code" in sent:
        code = body.employee_code.upper() if body.employee_code else None
        await _check_unique(db, None, code, user.id)
        user.employee_code = code
    if "department_id" in sent and body.department_id != user.department_id:
        await _check_refs(db, body.department_id, None)
        user.department_id = body.department_id
    if "job_title_id" in sent and body.job_title_id != user.job_title_id:
        await _check_refs(db, None, body.job_title_id)
        user.job_title_id = body.job_title_id
    after_ = _snapshot(user)
    if after_ != before:
        user.updated_at = datetime.now(UTC)
        changed = [k for k in after_ if after_[k] != before[k]]
        audit.record(
            db,
            actor_id,
            "user.update",
            "user",
            user.id,
            before={k: before[k] for k in changed},
            after={k: after_[k] for k in changed},
        )
        if {"departmentId", "jobTitleId"} & set(changed):
            await db.flush()
            await standing_assignments.apply_to(db, [user.id], actor_id)  # UC-22 3b
    await db.commit()
    return await get_user(db, user.id)


async def _other_active_admins(db: AsyncSession, user_id: uuid.UUID) -> int:
    return (
        await db.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(User, User.id == UserRole.user_id)
            .where(
                UserRole.role == AppRole.ADMIN,
                User.status == UserStatus.ACTIVE,
                User.id != user_id,
            )
        )
        or 0
    )


def _last_admin() -> ProblemError:
    return ProblemError(
        409,
        "LAST_ADMIN",
        "Không thể gỡ Admin cuối cùng",
        detail="Hệ thống cần ít nhất một tài khoản Admin đang hoạt động.",
    )


async def _lock_admins(db: AsyncSession) -> None:
    """Two admins removing each other at once must not leave none (4a)."""
    await db.execute(select(func.pg_advisory_xact_lock(7_022_001)))


async def set_roles(
    db: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, wanted: list[StoredRole]
) -> AdminUser:
    await _lock_admins(db)
    user = await _user(db, user_id, lock=True)
    held = set((await roles_of(db, [user.id]))[user.id])
    new = set(wanted)
    if held == new:
        return await get_user(db, user.id)
    removed = held - new
    if (
        StoredRole.ADMIN in removed
        and user.status == UserStatus.ACTIVE
        and not await _other_active_admins(db, user.id)
    ):
        raise _last_admin()
    for role in removed:
        await db.execute(
            delete(UserRole).where(
                and_(UserRole.user_id == user.id, UserRole.role == AppRole(role.value))
            )
        )
    for role in new - held:
        db.add(UserRole(user_id=user.id, role=AppRole(role.value), granted_by=actor_id))
    if removed:
        await revoke_all_sessions(db, user.id, "ROLES_CHANGED")
    audit.record(
        db,
        actor_id,
        "user.roles",
        "user",
        user.id,
        before={"roles": sorted(r.value for r in held)},
        after={"roles": sorted(r.value for r in new)},
    )
    await db.commit()
    return await get_user(db, user.id)


async def disable_user(
    db: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID, reason: str
) -> AdminUser:
    """3a: the account stops, its learning data stays for the reports."""
    if user_id == actor_id:
        raise ProblemError(
            409, "CANNOT_DISABLE_SELF", "Không thể tự vô hiệu hóa tài khoản của mình"
        )
    await _lock_admins(db)
    user = await _user(db, user_id, lock=True)
    if user.status == UserStatus.DISABLED:
        return await get_user(db, user.id)
    roles = (await roles_of(db, [user.id]))[user.id]
    if StoredRole.ADMIN in roles and not await _other_active_admins(db, user.id):
        raise _last_admin()
    await mark_disabled(db, actor_id, user, reason)
    await db.commit()
    return await get_user(db, user.id)


async def mark_disabled(db: AsyncSession, actor_id: uuid.UUID, user: User, reason: str) -> None:
    now = datetime.now(UTC)
    user.status = UserStatus.DISABLED
    user.disabled_at = now
    user.disabled_reason = reason
    user.updated_at = now
    await revoke_all_sessions(db, user.id, "ACCOUNT_DISABLED")
    audit.record(db, actor_id, "user.disable", "user", user.id, after={"reason": reason})


async def enable_user(db: AsyncSession, actor_id: uuid.UUID, user_id: uuid.UUID) -> AdminUser:
    user = await _user(db, user_id, lock=True)
    if user.status == UserStatus.ACTIVE:
        return await get_user(db, user.id)
    user.status = UserStatus.ACTIVE
    user.disabled_at = None
    user.disabled_reason = None
    user.updated_at = datetime.now(UTC)
    audit.record(db, actor_id, "user.enable", "user", user.id)
    await db.flush()
    await standing_assignments.apply_to(db, [user.id], actor_id)
    await db.commit()
    return await get_user(db, user.id)


async def reset_password(
    db: AsyncSession, redis: Redis, actor_id: uuid.UUID, user_id: uuid.UUID, password: str
) -> None:
    """3c: a new password the user must change at the next login; signed out everywhere."""
    user = await _user(db, user_id, lock=True)
    check_password(password, user.email)
    user.password_hash = hash_password(password)
    user.password_changed_at = datetime.now(UTC)
    user.must_change_password = True
    await revoke_all_sessions(db, user.id, "PASSWORD_RESET")
    audit.record(db, actor_id, "user.password_reset", "user", user.id)
    await db.commit()
    try:
        await login_lock.reset(redis, user.email)
    except Exception:  # noqa: BLE001 — Redis down: the lock expires by itself
        pass

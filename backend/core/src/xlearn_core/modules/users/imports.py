"""Importing users from Excel (UC-22 2a, 2b, 3a).

The browser reads the file and sends its rows; the same rows are checked twice: once as a
dry run for the preview, once more when the admin confirms (the data may have changed in
between). Each row becomes CREATE, UPDATE, DISABLE, UNCHANGED or ERROR; rows with an error are
skipped. The import never gives or takes the Admin role and never disables an admin: that is
done by hand on the user's page.
"""

from __future__ import annotations

import asyncio
import enum
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common import audit, standing_assignments
from xlearn_core.common.db.models.core import (
    AppRole,
    Department,
    JobTitle,
    User,
    UserRole,
    UserSource,
    UserStatus,
)
from xlearn_core.modules.auth import passwords
from xlearn_core.modules.auth.repository import revoke_all_sessions
from xlearn_core.modules.users import accounts
from xlearn_core.modules.users.schemas import (
    ImportAction,
    ImportCounts,
    StoredRole,
    UserImportInput,
    UserImportPreview,
    UserImportPreviewRow,
    UserImportRowInput,
)
from xlearn_shared.ids import uuid7

_EMAIL = TypeAdapter(EmailStr)
_TEACHING = {StoredRole.INSTRUCTOR, StoredRole.TRAINING_MANAGER}
_ROLE_NAMES = {
    "learner": None,
    "hoc vien": None,
    "nguoi hoc": None,
    "instructor": StoredRole.INSTRUCTOR,
    "giang vien": StoredRole.INSTRUCTOR,
    "training manager": StoredRole.TRAINING_MANAGER,
    "training_manager": StoredRole.TRAINING_MANAGER,
    "quan ly dao tao": StoredRole.TRAINING_MANAGER,
}
_ROLE_LABELS = {
    StoredRole.INSTRUCTOR: "Instructor",
    StoredRole.TRAINING_MANAGER: "Quản lý đào tạo",
    StoredRole.ADMIN: "Admin",
}
_ACTIVE_WORDS = {"", "hoat dong", "active", "dang lam viec"}
_DISABLED_WORDS = {"nghi viec", "vo hieu hoa", "disabled", "inactive", "da nghi"}


class _Status(enum.Enum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"


def _plain(value: str) -> str:
    """Lower case, no accents, single spaces: 'Nghỉ  việc' → 'nghi viec'."""
    text = unicodedata.normalize("NFD", value.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", text).strip().lower()


def _cell(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").replace("\x00", "")).strip()


@dataclass
class _Checked:
    row_no: int
    email: str
    full_name: str
    action: ImportAction = ImportAction.UNCHANGED
    error: str | None = None
    changes: list[str] = field(default_factory=list)
    user: User | None = None
    # What the row asks for.
    employee_code: str | None = None
    department: Department | None = None
    job_title: JobTitle | None = None
    teaching_roles: set[StoredRole] | None = None  # None: leave roles alone
    status: _Status = _Status.ACTIVE
    password: str = ""


@dataclass
class _Lookups:
    users: dict[str, User]
    roles: dict[uuid.UUID, list[StoredRole]]
    departments: dict[str, Department]
    job_titles: dict[str, JobTitle]
    department_names: dict[uuid.UUID, str]
    job_title_names: dict[uuid.UUID, str]
    codes: dict[str, uuid.UUID]  # employee code → user


async def _lookups(db: AsyncSession, rows: list[UserImportRowInput]) -> _Lookups:
    emails = {_cell(r.email).lower() for r in rows if r.email}
    codes = {_cell(r.employee_code).upper() for r in rows if r.employee_code}
    users = {
        u.email.lower(): u
        for u in (await db.scalars(select(User).where(User.email.in_(emails)))).all()
    }
    taken = {
        (c or "").upper(): i
        for i, c in await db.execute(
            select(User.id, User.employee_code).where(func.upper(User.employee_code).in_(codes))
        )
    }
    departments = list((await db.scalars(select(Department))).all())
    job_titles = list((await db.scalars(select(JobTitle))).all())
    return _Lookups(
        users=users,
        roles=await accounts.roles_of(db, (u.id for u in users.values())),
        departments={d.code.upper(): d for d in departments},
        job_titles={j.code.upper(): j for j in job_titles},
        department_names={d.id: d.name for d in departments},
        job_title_names={j.id: j.name for j in job_titles},
        codes=taken,
    )


def _parse_roles(value: str) -> set[StoredRole] | str | None:
    """None: empty cell. A string is the error."""
    if not value:
        return None
    roles: set[StoredRole] = set()
    for part in re.split(r"[,;/]", value):
        name = _plain(part)
        if not name:
            continue
        if name == "admin":
            return "Không gán hoặc gỡ vai trò Admin bằng tệp nhập"
        if name not in _ROLE_NAMES:
            return f"Vai trò “{part.strip()}” không hợp lệ"
        role = _ROLE_NAMES[name]
        if role:
            roles.add(role)
    return roles


def _check(row: UserImportRowInput, look: _Lookups, seen: dict[str, set[str]]) -> _Checked:
    email = _cell(row.email).lower()
    out = _Checked(row_no=row.row_no, email=email, full_name=_cell(row.full_name))

    def fail(message: str) -> _Checked:
        out.action = ImportAction.ERROR
        out.error = message
        return out

    if not email:
        return fail("Thiếu email")
    try:
        _EMAIL.validate_python(email)
    except ValidationError:
        return fail("Email không hợp lệ")
    if len(email) > 200:
        return fail("Email quá dài")
    if email in seen["emails"]:
        return fail("Email lặp lại trong tệp")
    seen["emails"].add(email)
    if len(out.full_name) > 200:
        return fail("Họ và tên quá dài")

    user = look.users.get(email)
    out.user = user
    if not user and not out.full_name:
        return fail("Thiếu họ và tên")

    code = _cell(row.employee_code).upper() or None
    if code:
        if len(code) > 30:
            return fail("Mã nhân viên quá dài")
        if code in seen["codes"]:
            return fail("Mã nhân viên lặp lại trong tệp")
        seen["codes"].add(code)
        owner = look.codes.get(code)
        if owner and (user is None or owner != user.id):
            return fail(f"Mã nhân viên {code} đã thuộc tài khoản khác")
    out.employee_code = code

    department_code = _cell(row.department_code).upper()
    if department_code:
        department = look.departments.get(department_code)
        if department is None or not department.is_active:
            return fail(f"Phòng ban “{department_code}” không tồn tại hoặc đã ngưng dùng")
        out.department = department
    job_title_code = _cell(row.job_title_code).upper()
    if job_title_code:
        job_title = look.job_titles.get(job_title_code)
        if job_title is None or not job_title.is_active:
            return fail(f"Chức danh “{job_title_code}” không tồn tại hoặc đã ngưng dùng")
        out.job_title = job_title

    roles = _parse_roles(_cell(row.roles))
    if isinstance(roles, str):
        return fail(roles)
    out.teaching_roles = roles

    status = _plain(_cell(row.status))
    if status in _DISABLED_WORDS:
        out.status = _Status.DISABLED
    elif status not in _ACTIVE_WORDS:
        return fail(f"Trạng thái “{_cell(row.status)}” không hợp lệ (Hoạt động / Nghỉ việc)")

    if user is None:
        return _check_new(out, look, row)
    return _check_existing(out, look, user)


def _check_new(out: _Checked, look: _Lookups, row: UserImportRowInput) -> _Checked:
    if out.status == _Status.DISABLED:
        out.action = ImportAction.ERROR
        out.error = "Người đã nghỉ việc chưa có tài khoản: không tạo"
        return out
    out.password = row.password or ""
    if not out.password:
        out.action = ImportAction.ERROR
        out.error = "Thiếu mật khẩu ban đầu cho tài khoản mới"
        return out
    problems = passwords.password_problems(out.password, email=out.email)
    if problems or len(out.password) > 128:
        out.action = ImportAction.ERROR
        out.error = problems[0].message if problems else "Mật khẩu quá dài"
        return out
    out.action = ImportAction.CREATE
    parts = [
        out.department.name if out.department else None,
        out.job_title.name if out.job_title else None,
        *[_ROLE_LABELS[r] for r in sorted(out.teaching_roles or (), key=list(StoredRole).index)],
    ]
    out.changes = [" · ".join(p for p in parts if p) or "Learner"]
    return out


def _check_existing(out: _Checked, look: _Lookups, user: User) -> _Checked:
    held = set(look.roles.get(user.id, []))
    if out.status == _Status.DISABLED:
        if user.status == UserStatus.DISABLED:
            return out  # already disabled: nothing else changes
        if StoredRole.ADMIN in held:
            out.action = ImportAction.ERROR
            out.error = "Không vô hiệu hóa Admin bằng tệp nhập"
            return out
        out.action = ImportAction.DISABLE
        out.changes = ["Trạng thái: Nghỉ việc"]
        return out

    changes: list[str] = []
    if user.status == UserStatus.DISABLED:
        changes.append("Kích hoạt lại tài khoản")
    if out.full_name and out.full_name != user.full_name:
        changes.append(f"Họ tên: {user.full_name} → {out.full_name}")
    if out.employee_code and out.employee_code != (user.employee_code or "").upper():
        changes.append(f"Mã nhân viên: {user.employee_code or '—'} → {out.employee_code}")
    if out.department and out.department.id != user.department_id:
        old = look.department_names.get(user.department_id) if user.department_id else None
        changes.append(f"Phòng ban: {old or '—'} → {out.department.name}")
    if out.job_title and out.job_title.id != user.job_title_id:
        old = look.job_title_names.get(user.job_title_id) if user.job_title_id else None
        changes.append(f"Chức danh: {old or '—'} → {out.job_title.name}")
    if out.teaching_roles is not None:
        for role in sorted(out.teaching_roles - held, key=list(StoredRole).index):
            changes.append(f"Vai trò: thêm {_ROLE_LABELS[role]}")
        for role in sorted((held & _TEACHING) - out.teaching_roles, key=list(StoredRole).index):
            changes.append(f"Vai trò: gỡ {_ROLE_LABELS[role]}")
    out.changes = changes
    out.action = ImportAction.UPDATE if changes else ImportAction.UNCHANGED
    return out


async def _check_all(db: AsyncSession, body: UserImportInput) -> list[_Checked]:
    look = await _lookups(db, body.rows)
    seen: dict[str, set[str]] = {"emails": set(), "codes": set()}
    return [_check(row, look, seen) for row in body.rows]


def _counts(checked: list[_Checked]) -> ImportCounts:
    def n(action: ImportAction) -> int:
        return sum(1 for c in checked if c.action == action)

    return ImportCounts(
        create=n(ImportAction.CREATE),
        update=n(ImportAction.UPDATE),
        disable=n(ImportAction.DISABLE),
        unchanged=n(ImportAction.UNCHANGED),
        error=n(ImportAction.ERROR),
    )


async def preview(db: AsyncSession, body: UserImportInput) -> UserImportPreview:
    checked = await _check_all(db, body)
    return UserImportPreview(
        rows=[
            UserImportPreviewRow(
                row_no=c.row_no,
                email=c.email,
                full_name=c.full_name or (c.user.full_name if c.user else ""),
                action=c.action,
                changes=c.changes,
                error=c.error,
                user_id=c.user.id if c.user else None,
            )
            for c in checked
        ],
        counts=_counts(checked),
    )


async def apply(
    db: AsyncSession, actor_id: uuid.UUID, body: UserImportInput, *, file_name: str | None
) -> ImportCounts:
    """Applies every row without an error, in one transaction."""
    # Serialised with role changes, so no admin check can be outrun.
    await db.execute(select(func.pg_advisory_xact_lock(7_022_001)))
    checked = await _check_all(db, body)
    hashes: dict[str, str] = {}
    now = datetime.now(UTC)
    for c in checked:
        if c.action == ImportAction.CREATE:
            if c.password not in hashes:
                # The same initial password for many rows is hashed once (bcrypt is slow).
                hashes[c.password] = await asyncio.to_thread(accounts.hash_password, c.password)
            user = accounts.add_user(
                db,
                full_name=c.full_name,
                email=c.email,
                employee_code=c.employee_code,
                department_id=c.department.id if c.department else None,
                job_title_id=c.job_title.id if c.job_title else None,
                password_hash=hashes[c.password],
                roles=c.teaching_roles or (),
                source=UserSource.IMPORT,
                actor_id=actor_id,
            )
            c.user = user
        elif c.action == ImportAction.DISABLE and c.user:
            await accounts.mark_disabled(db, actor_id, c.user, "Nghỉ việc (nhập từ Excel)")
        elif c.action == ImportAction.UPDATE and c.user:
            await _update(db, actor_id, c, now)
    counts = _counts(checked)
    await db.flush()
    # UC-15 7a: new, moved and re-enabled people get the standing assignments.
    touched = [
        c.user.id
        for c in checked
        if c.user and c.action in (ImportAction.CREATE, ImportAction.UPDATE)
    ]
    await standing_assignments.apply_to(db, touched, actor_id)
    audit.record(
        db,
        actor_id,
        "user.import",
        "user_import",
        uuid7(),
        after={"fileName": file_name, **counts.model_dump(by_alias=True)},
    )
    await db.commit()
    return counts


async def _update(db: AsyncSession, actor_id: uuid.UUID, c: _Checked, now: datetime) -> None:
    user = c.user
    assert user is not None
    if user.status == UserStatus.DISABLED:
        user.status = UserStatus.ACTIVE
        user.disabled_at = None
        user.disabled_reason = None
    if c.full_name:
        user.full_name = c.full_name
    if c.employee_code:
        user.employee_code = c.employee_code
    if c.department:
        user.department_id = c.department.id
    if c.job_title:
        user.job_title_id = c.job_title.id
    user.updated_at = now
    if c.teaching_roles is not None:
        held = {
            StoredRole(r.value)
            for r in await db.scalars(select(UserRole.role).where(UserRole.user_id == user.id))
        }
        removed = (held & _TEACHING) - c.teaching_roles
        for role in removed:
            await db.execute(
                delete(UserRole).where(
                    and_(UserRole.user_id == user.id, UserRole.role == AppRole(role.value))
                )
            )
        for role in c.teaching_roles - held:
            db.add(UserRole(user_id=user.id, role=AppRole(role.value), granted_by=actor_id))
        if removed:
            await revoke_all_sessions(db, user.id, "ROLES_CHANGED")
    audit.record(db, actor_id, "user.update", "user", user.id, after={"import": c.changes})

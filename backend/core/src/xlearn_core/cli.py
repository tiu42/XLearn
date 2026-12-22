"""Admin CLI until the Admin screens exist (UC-22).

uv run python -m xlearn_core.cli gen-keys
uv run python -m xlearn_core.cli create-user --email a@x.internal --name "Nguyễn Văn A" --role ADMIN
uv run python -m xlearn_core.cli seed-dev
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from xlearn_core.common.db.models.core import AppRole, User, UserRole, UserSource
from xlearn_core.common.db.session import _sessionmaker, dispose_engine
from xlearn_core.dev_exams import seed_exams
from xlearn_core.dev_seed import seed_courses
from xlearn_core.modules.auth import passwords, tokens
from xlearn_core.settings import get_settings
from xlearn_shared.ids import uuid7

# Local development only. All share one password that meets the password rule.
DEV_PASSWORD = "Hoc-tap-moi-ngay-2026"
DEV_USERS: list[tuple[str, str, list[AppRole], bool]] = [
    ("admin@x.internal", "Quản trị viên", [AppRole.ADMIN], False),
    # A training manager: owns the sample courses and exams (22/12/2026).
    ("instructor@x.internal", "Trần Giảng Viên", [AppRole.TRAINING_MANAGER], False),
    ("learner@x.internal", "Nguyễn Minh Anh", [], False),
    ("multi@x.internal", "Lê Đa Vai Trò", [AppRole.INSTRUCTOR, AppRole.ADMIN], False),
    # Must change the password at first login (UC-01 6a).
    ("newbie@x.internal", "Phạm Nhân Viên Mới", [], True),
    # People to assign to courses (UC-15 step 7), and an instructor invited to two of them.
    ("instructor2@x.internal", "Hoàng Thu Trang", [AppRole.INSTRUCTOR], False),
    ("an.le@x.internal", "Lê Hoài An", [], False),
    ("binh.vu@x.internal", "Vũ Thanh Bình", [], False),
    ("chi.do@x.internal", "Đỗ Kim Chi", [], False),
    ("dung.bui@x.internal", "Bùi Tiến Dũng", [], False),
    ("ha.dang@x.internal", "Đặng Thu Hà", [], False),
    ("khoa.ngo@x.internal", "Ngô Đăng Khoa", [], False),
    ("linh.pham@x.internal", "Phạm Khánh Linh", [], False),
    ("nam.tran@x.internal", "Trần Hải Nam", [], False),
]


def gen_keys(force: bool) -> None:
    s = get_settings()
    if s.jwt_private_key_path.exists() and not force:
        print(f"Keys already exist at {s.jwt_private_key_path.parent} (use --force to replace).")
        return
    private_pem, public_pem = tokens.generate_key_pair()
    s.jwt_private_key_path.parent.mkdir(parents=True, exist_ok=True)
    s.jwt_private_key_path.write_bytes(private_pem)
    s.jwt_public_key_path.write_bytes(public_pem)
    print(f"Wrote {s.jwt_private_key_path} and {s.jwt_public_key_path}")


async def create_user(
    email: str,
    name: str,
    password: str,
    roles: list[AppRole],
    *,
    must_change_password: bool,
    check_rule: bool = True,
) -> bool:
    """Creates the user; returns False if the email is taken."""
    if check_rule:
        problems = passwords.password_problems(password, email=email)
        if problems:
            raise SystemExit("Weak password: " + "; ".join(p.message or p.code for p in problems))
    async with _sessionmaker()() as db:
        if await db.scalar(select(User.id).where(User.email == email)):
            return False
        user = User(
            id=uuid7(),
            email=email,
            full_name=name,
            password_hash=passwords.hash_password(password, rounds=get_settings().bcrypt_rounds),
            must_change_password=must_change_password,
            source=UserSource.MANUAL,
        )
        db.add(user)
        await db.flush()
        for role in roles:
            # Bootstrap: the first users grant their own roles.
            db.add(UserRole(user_id=user.id, role=role, granted_by=user.id))
        await db.commit()
    return True


async def seed_dev() -> None:
    for email, name, roles, must_change in DEV_USERS:
        created = await create_user(
            email, name, DEV_PASSWORD, roles, must_change_password=must_change
        )
        print(f"{'created' if created else 'exists '}  {email}")
    async with _sessionmaker()() as db:
        print(f"created  {await seed_courses(db)} sample courses")
        print(f"created  {await seed_exams(db)} sample exams")
    print(f"Password for all: {DEV_PASSWORD}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="xlearn_core.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("gen-keys", help="Generate the RSA key pair for access tokens")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("create-user", help="Create a user (Learner, plus --role)")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--role", action="append", choices=[r.value for r in AppRole], default=[])
    p.add_argument(
        "--no-must-change", action="store_true", help="Do not force a change at first login"
    )

    sub.add_parser("seed-dev", help="Create the local development accounts and sample courses")

    args = parser.parse_args(argv)

    if args.command == "gen-keys":
        gen_keys(args.force)
        return

    async def run() -> None:
        try:
            if args.command == "create-user":
                password = getpass.getpass("Initial password: ")
                ok = await create_user(
                    args.email,
                    args.name,
                    password,
                    [AppRole(r) for r in args.role],
                    must_change_password=not args.no_must_change,
                )
                print("created" if ok else "email already exists")
                if not ok:
                    sys.exit(1)
            elif args.command == "seed-dev":
                await seed_dev()
        finally:
            await dispose_engine()

    # psycopg async cannot run on the Windows default ProactorEventLoop.
    asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()

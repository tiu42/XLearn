"""UC-01 against PostgreSQL + Redis: login, lock, refresh, logout, password change, RBAC."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from xlearn_core.common.auth.deps import CurrentUser, require_roles
from xlearn_core.main import app
from xlearn_core.modules.auth.passwords import hash_password
from xlearn_core.modules.auth.router import router as auth_router
from xlearn_shared.ids import uuid7
from xlearn_shared.problem import install_problem_handlers

PASSWORD = "con-meo-tren-mai-nha"
NEW_PASSWORD = "Trang vang 7 bong lua"


def make_user(
    engine: Engine,
    email: str = "minh.anh@x.internal",
    *,
    roles: tuple[str, ...] = (),
    status: str = "ACTIVE",
    must_change: bool = False,
) -> uuid.UUID:
    user_id = uuid7()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO core.users (id, email, full_name, password_hash, status, source,"
                " must_change_password) VALUES (:id, :email, 'Nguyễn Minh Anh', :h,"
                " CAST(:status AS core.user_status), 'MANUAL', :mc)"
            ),
            {
                "id": user_id,
                "email": email,
                "h": hash_password(PASSWORD, rounds=4),
                "status": status,
                "mc": must_change,
            },
        )
        for role in roles:
            conn.execute(
                text(
                    "INSERT INTO core.user_roles (user_id, role, granted_by)"
                    " VALUES (:u, CAST(:r AS core.app_role), :u)"
                ),
                {"u": user_id, "r": role},
            )
    return user_id


@pytest.fixture
def client(db: Engine) -> Iterator[TestClient]:
    # https: the refresh cookie is Secure, so it is only sent over https.
    with TestClient(app, base_url="https://testserver") as c:
        yield c


def login(client: TestClient, email: str = "minh.anh@x.internal", **extra: Any) -> Any:
    return client.post("/auth/login", json={"email": email, "password": PASSWORD, **extra})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- Login -----------------------------------------------------------------------


def test_login_success_sets_session_cookie(client: TestClient, db: Engine) -> None:
    make_user(db, roles=("INSTRUCTOR",))
    res = login(client)
    assert res.status_code == 200
    body = res.json()
    assert body["expiresIn"] == 900
    assert body["mustChangePassword"] is False
    cookie = res.headers["set-cookie"]
    assert "xl_rt=" in cookie
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=strict" in cookie
    assert "Max-Age" not in cookie  # not remembered: gone with the browser

    me = client.get("/me", headers=bearer(body["accessToken"]))
    assert me.status_code == 200
    assert me.json()["roles"] == ["LEARNER", "INSTRUCTOR"]
    assert me.json()["displayName"] == "Nguyễn Minh Anh"

    with db.connect() as conn:
        results = conn.scalars(text("SELECT result::text FROM core.login_events")).all()
        assert results == ["SUCCESS"]


def test_remember_me_makes_cookie_persistent(client: TestClient, db: Engine) -> None:
    make_user(db)
    res = login(client, rememberMe=True)
    assert "Max-Age=604800" in res.headers["set-cookie"]


def test_email_is_case_insensitive(client: TestClient, db: Engine) -> None:
    make_user(db)
    assert login(client, "Minh.Anh@X.Internal").status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient, db: Engine) -> None:
    make_user(db)
    wrong_pw = client.post(
        "/auth/login", json={"email": "minh.anh@x.internal", "password": "sai-mat-khau-roi"}
    )
    unknown = client.post("/auth/login", json={"email": "ai.do@x.internal", "password": PASSWORD})
    for res in (wrong_pw, unknown):
        assert res.status_code == 401
        assert res.json()["code"] == "INVALID_CREDENTIALS"
        assert res.json()["title"] == "Email hoặc mật khẩu không đúng"


def test_five_failures_lock_the_email(client: TestClient, db: Engine) -> None:
    make_user(db)
    bad = {"email": "minh.anh@x.internal", "password": "sai-mat-khau-roi"}
    for _ in range(4):
        assert client.post("/auth/login", json=bad).status_code == 401
    fifth = client.post("/auth/login", json=bad)
    assert fifth.status_code == 429
    assert fifth.json()["code"] == "LOGIN_LOCKED"
    assert int(fifth.headers["retry-after"]) == 900

    # Even the right password is refused while locked.
    locked = login(client)
    assert locked.status_code == 429
    assert 0 < int(locked.headers["retry-after"]) <= 900


def test_unknown_email_gets_locked_too(client: TestClient, db: Engine) -> None:
    bad = {"email": "ai.do@x.internal", "password": "sai-mat-khau-roi"}
    statuses = [client.post("/auth/login", json=bad).status_code for _ in range(5)]
    assert statuses == [401, 401, 401, 401, 429]


def test_disabled_account(client: TestClient, db: Engine) -> None:
    make_user(db, status="DISABLED")
    res = login(client)
    assert res.status_code == 403
    assert res.json()["code"] == "ACCOUNT_DISABLED"


def test_must_change_password_flag(client: TestClient, db: Engine) -> None:
    make_user(db, must_change=True)
    assert login(client).json()["mustChangePassword"] is True


def test_login_rejects_unknown_fields(client: TestClient, db: Engine) -> None:
    res = client.post("/auth/login", json={"email": "a@x.internal", "password": "x", "foo": 1})
    assert res.status_code == 400
    assert res.json()["code"] == "VALIDATION_FAILED"


# --- Access token and session ------------------------------------------------------


def test_me_requires_token(client: TestClient, db: Engine) -> None:
    res = client.get("/me")
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHENTICATED"
    assert res.headers["www-authenticate"].startswith("Bearer")
    assert client.get("/me", headers=bearer("not.a.jwt")).status_code == 401


def test_refresh_rotates_the_token(client: TestClient, db: Engine) -> None:
    make_user(db)
    login(client)
    old_cookie = client.cookies.get("xl_rt")

    res = client.post("/auth/refresh")
    assert res.status_code == 200
    assert client.get("/me", headers=bearer(res.json()["accessToken"])).status_code == 200
    assert client.cookies.get("xl_rt") != old_cookie

    # The rotated-out token no longer works, and the failed call clears the cookie.
    client.cookies.clear()
    client.cookies.set("xl_rt", old_cookie or "", domain="testserver", path="/auth")
    reused = client.post("/auth/refresh")
    assert reused.status_code == 401
    assert "xl_rt=" in reused.headers["set-cookie"]


def test_refresh_keeps_remember_me(client: TestClient, db: Engine) -> None:
    make_user(db)
    login(client, rememberMe=True)
    res = client.post("/auth/refresh")
    assert "Max-Age=604800" in res.headers["set-cookie"]


def test_logout_revokes_session(client: TestClient, db: Engine) -> None:
    make_user(db)
    token = login(client).json()["accessToken"]
    assert client.post("/auth/logout", headers=bearer(token)).status_code == 204
    assert client.get("/me", headers=bearer(token)).status_code == 401
    assert client.post("/auth/refresh").status_code == 401


# --- Change password (6a) -----------------------------------------------------------


def change(client: TestClient, token: str, current: str, new: str) -> Any:
    return client.post(
        "/me/password",
        headers=bearer(token),
        json={"currentPassword": current, "newPassword": new},
    )


def test_change_password_signs_out_everywhere(client: TestClient, db: Engine) -> None:
    make_user(db, must_change=True)
    # Two devices: log in twice, keep each device's refresh cookie.
    phone_token = login(client).json()["accessToken"]
    phone_cookie = client.cookies.get("xl_rt") or ""
    laptop_token = login(client).json()["accessToken"]

    res = change(client, laptop_token, PASSWORD, NEW_PASSWORD)
    assert res.status_code == 200
    new_token = res.json()["accessToken"]

    # Every old session is gone, the new one works.
    assert client.get("/me", headers=bearer(laptop_token)).status_code == 401
    assert client.get("/me", headers=bearer(phone_token)).status_code == 401
    me = client.get("/me", headers=bearer(new_token))
    assert me.status_code == 200
    assert me.json()["mustChangePassword"] is False

    client.cookies.clear()
    client.cookies.set("xl_rt", phone_cookie, domain="testserver", path="/auth")
    assert client.post("/auth/refresh").status_code == 401

    assert login(client).status_code == 401  # old password
    relogin = client.post(
        "/auth/login", json={"email": "minh.anh@x.internal", "password": NEW_PASSWORD}
    )
    assert relogin.status_code == 200


def test_change_password_errors(client: TestClient, db: Engine) -> None:
    make_user(db)
    token = login(client).json()["accessToken"]

    wrong = change(client, token, "khong-phai-mat-khau", NEW_PASSWORD)
    assert wrong.status_code == 422
    assert wrong.json()["code"] == "WRONG_CURRENT_PASSWORD"

    weak = change(client, token, PASSWORD, "Password2026!")
    assert weak.status_code == 422
    assert weak.json()["code"] == "WEAK_PASSWORD"
    assert weak.json()["errors"][0]["field"] == "newPassword"

    same = change(client, token, PASSWORD, PASSWORD)
    assert same.status_code == 422
    assert same.json()["errors"][0]["code"] == "SAME_AS_CURRENT"

    too_short = change(client, token, PASSWORD, "ngan-qua")
    assert too_short.status_code == 400


# --- RBAC (x-roles) -------------------------------------------------------------------

# One app (and so one event loop) serves both login and the guarded routes.
rbac_app = FastAPI(lifespan=app.router.lifespan_context)
install_problem_handlers(rbac_app)
rbac_app.include_router(auth_router)


@rbac_app.get("/teach-only")
async def teach_only(
    user: Annotated[CurrentUser, Depends(require_roles("INSTRUCTOR"))],
) -> dict[str, str]:
    return {"ok": "yes"}


@rbac_app.get("/admin-only")
async def admin_only(
    user: Annotated[CurrentUser, Depends(require_roles("ADMIN"))],
) -> dict[str, str]:
    return {"ok": "yes"}


@pytest.mark.parametrize(
    ("roles", "teach", "admin"),
    [
        ((), 403, 403),
        (("INSTRUCTOR",), 200, 403),
        (("ADMIN",), 200, 200),  # Admin passes every role check (2.1)
    ],
)
def test_role_matrix(db: Engine, roles: tuple[str, ...], teach: int, admin: int) -> None:
    make_user(db, roles=roles)
    with TestClient(rbac_app, base_url="https://testserver") as rbac:
        token = login(rbac).json()["accessToken"]
        assert rbac.get("/teach-only", headers=bearer(token)).status_code == teach
        assert rbac.get("/admin-only", headers=bearer(token)).status_code == admin


def test_jwks_publishes_the_public_key(client: TestClient, db: Engine) -> None:
    keys = client.get("/internal/jwks.json").json()["keys"]
    assert keys[0]["kty"] == "RSA" and keys[0]["alg"] == "RS256"

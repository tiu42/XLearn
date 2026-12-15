"""Password hashing and the password rule (NFR-SEC-01).

Hashing: bcrypt (cost from settings, 12 in production). bcrypt only reads the first
72 bytes, and a 128-character password can be far longer in UTF-8, so the password is
first reduced with SHA-256 and base64 (44 bytes). Every byte then counts.

Rule (decision 14/12/2026, replaces Q-57), after NIST SP 800-63B and OWASP:
12 to 128 characters, no composition rules (no forced upper/lower/digit/symbol),
but reject what is easy to guess: common passwords and their l33t variants,
the user's email, the product name, too few distinct characters and keyboard runs.
"""

from __future__ import annotations

import base64
import hashlib
import re
from functools import lru_cache

import bcrypt

from xlearn_shared.problem import FieldError, ProblemError

MIN_LENGTH = 12
MAX_LENGTH = 128
MIN_DISTINCT_CHARS = 5

# A password whose letters, once l33t is undone and digits/symbols are dropped, are
# one of these words is rejected: "Password2026!" and "M@tkhau123456" both fail.
COMMON_WORDS = frozenset(
    {
        "password",
        "passw",
        "passwd",
        "pass",
        "matkhau",
        "mk",
        "admin",
        "administrator",
        "root",
        "user",
        "guest",
        "test",
        "welcome",
        "letmein",
        "iloveyou",
        "qwerty",
        "qwertyuiop",
        "asdfgh",
        "asdfghjkl",
        "zxcvbn",
        "abc",
        "abcd",
        "abcdef",
        "abcxyz",
        "changeme",
        "secret",
        "login",
        "master",
        "dragon",
        "monkey",
        "sunshine",
        "princess",
        "football",
        "baseball",
        "superman",
        "batman",
        "trustno",
        "starwars",
        "whatever",
        "computer",
        "internet",
        "hello",
        "xinchao",
        "anhyeuem",
        "emyeuanh",
        "yeuem",
        "vietnam",
        "hanoi",
        "saigon",
        "congty",
        "company",
        "xlearn",
        "learn",
        "hoctap",
    }
)
# Substrings never allowed, whatever surrounds them.
BANNED_PARTS = ("xlearn",)

_LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"}
)
_RUNS = (
    "0123456789012345678901234567890",
    "abcdefghijklmnopqrstuvwxyz",
    "qwertyuiopasdfghjklzxcvbnm",
    "1qaz2wsx3edc4rfv5tgb6yhn7ujm8ik9ol0p",
)


def _prehash(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str, rounds: int = 12) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt(rounds=rounds)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prehash(password), password_hash.encode("ascii"))
    except ValueError:
        return False


@lru_cache
def dummy_hash(rounds: int) -> str:
    """Checked when the email matches no user, so both paths cost one bcrypt (UC-01 2a)."""
    return hash_password("timing-equaliser-not-a-real-password", rounds=rounds)


def _is_keyboard_run(lowered: str) -> bool:
    for run in _RUNS:
        if lowered in run or lowered in run[::-1]:
            return True
    return False


def password_problems(password: str, *, email: str | None = None) -> list[FieldError]:
    """Reasons the password breaks the rule; empty when it is acceptable."""
    errors: list[FieldError] = []

    def fail(code: str, message: str) -> None:
        errors.append(FieldError(field="newPassword", code=code, message=message))

    if len(password) < MIN_LENGTH:
        fail("TOO_SHORT", f"Mật khẩu cần ít nhất {MIN_LENGTH} ký tự.")
    if len(password) > MAX_LENGTH:
        fail("TOO_LONG", f"Mật khẩu tối đa {MAX_LENGTH} ký tự.")

    lowered = password.lower()
    # "P@ssw0rd2026!" → drop the digits/symbols around it → "p@ssw0rd" → undo l33t → "password".
    core = re.sub(r"^[\d\W_]+|[\d\W_]+$", "", lowered)
    letters = re.sub(r"[^a-z]", "", core.translate(_LEET))

    if email:
        local = email.split("@", 1)[0].lower()
        local_parts = {local, *re.split(r"[._+-]", local)}
        if any(len(p) >= 4 and p in lowered for p in local_parts):
            fail("CONTAINS_EMAIL", "Mật khẩu không được chứa email của bạn.")
    if any(part in lowered for part in BANNED_PARTS):
        fail("CONTAINS_PRODUCT_NAME", "Mật khẩu không được chứa tên hệ thống.")
    if letters in COMMON_WORDS:
        fail("TOO_COMMON", "Mật khẩu quá phổ biến, dễ đoán.")
    if len(set(password)) < MIN_DISTINCT_CHARS or _is_keyboard_run(lowered):
        fail("TOO_SIMPLE", "Mật khẩu quá đơn giản (lặp ký tự hoặc dãy phím liền nhau).")
    return errors


def ensure_acceptable(password: str, *, email: str) -> None:
    errors = password_problems(password, email=email)
    if errors:
        raise ProblemError(
            422,
            "WEAK_PASSWORD",
            "Mật khẩu mới chưa đạt yêu cầu",
            detail=errors[0].message,
            errors=errors,
        )

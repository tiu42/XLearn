import pytest

from xlearn_core.modules.auth.passwords import (
    hash_password,
    password_problems,
    verify_password,
)


def codes(password: str, email: str = "minh.anh@x.internal") -> set[str]:
    return {e.code for e in password_problems(password, email=email)}


@pytest.mark.parametrize(
    "password",
    [
        "con-meo-tren-mai-nha",
        "Trang vang 7 bong lua",
        "mua thu Ha Noi 1987",
        "c0rrect horse battery",
    ],
)
def test_long_passphrases_pass_without_composition_rules(password: str) -> None:
    assert codes(password) == set()


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("Ngan-qua-1", "TOO_SHORT"),
        ("x" * 129, "TOO_LONG"),
        ("Password2026!", "TOO_COMMON"),
        ("P@ssw0rd12345", "TOO_COMMON"),
        ("Matkhau@123456", "TOO_COMMON"),
        ("minh.anh-2026-moi", "CONTAINS_EMAIL"),
        ("hoc-xlearn-moi-ngay", "CONTAINS_PRODUCT_NAME"),
        ("aaaaaaaaaaaaaa", "TOO_SIMPLE"),
        ("123456789012", "TOO_SIMPLE"),
        ("qwertyuiopasdf", "TOO_SIMPLE"),
    ],
)
def test_easy_passwords_fail(password: str, code: str) -> None:
    assert code in codes(password)


def test_hash_roundtrip_and_long_unicode_password() -> None:
    # Over 72 bytes in UTF-8: every byte must still count (SHA-256 pre-hash).
    long_pw = "mật khẩu rất dài " * 6
    h = hash_password(long_pw, rounds=4)
    assert verify_password(long_pw, h)
    assert not verify_password(long_pw[:-1] + "x", h)
    assert not verify_password("anything", "not-a-bcrypt-hash")

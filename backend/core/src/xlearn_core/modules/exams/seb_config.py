"""The .seb file of an exam and its Config Key (UC-20 2a), as Moodle's quizaccess_seb does it.

A .seb file without a password is an XML property list. Its Config Key is the SHA-256 of the
settings written as "SEB-JSON" (safeexambrowser.org/developer/seb-config-key.html): keys sorted
without regard to case, ``originatorVersion`` and empty dictionaries left out, no spaces and no
escaping. SEB works out the same key from the file it opened and sends it, hashed with the URL,
with every request (seb.py checks it).

Nothing here touches AI (NFR-AI-08).
"""

from __future__ import annotations

import base64
import hashlib
import plistlib
import uuid
import zlib
from datetime import datetime
from typing import Any

from xlearn_shared.problem import ProblemError

MAX_BYTES = 1024 * 1024
MAX_UNPACKED = 4 * MAX_BYTES
MEDIA_TYPE = "application/seb"

# What a file starts with once unzipped when it is encrypted: a password (for the exam or for
# setting up a computer) or a certificate.
_ENCRYPTED = (b"pswd", b"pwcc", b"pkhs", b"phsk")
_PLAIN = b"plnd"
_GZIP = b"\x1f\x8b"


def _seb_json(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        members = (
            f'"{key}":{_seb_json(item)}'
            # Lower case first when only the case differs, as the published algorithm asks.
            for key, item in sorted(
                value.items(), key=lambda pair: (pair[0].lower(), pair[0].swapcase())
            )
            if item != {}
        )
        return "{" + ",".join(members) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_seb_json(item) for item in value) + "]"
    if isinstance(value, bytes):
        return f'"{base64.b64encode(value).decode()}"'
    if isinstance(value, datetime):
        return f'"{value:%Y-%m-%dT%H:%M:%S}+00:00"'
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int | float):
        return repr(value)
    return f'"{value}"'


def config_key(settings: dict[str, Any]) -> str:
    kept = {key: value for key, value in settings.items() if key != "originatorVersion"}
    return hashlib.sha256(_seb_json(kept).encode()).hexdigest()


def start_url(web_url: str, exam_id: uuid.UUID) -> str:
    return f"{web_url.rstrip('/')}/exams/{exam_id}"


def generate(web_url: str, exam_id: uuid.UUID, quit_url: str | None) -> tuple[bytes, str]:
    """(the file, its Config Key): SEB in full screen on the page of the exam. Only settings
    that matter are written; SEB keeps its own safe defaults for the others and leaves them
    out of the key."""
    settings: dict[str, Any] = {
        "originatorVersion": "Xlearn",
        "sebConfigPurpose": 0,  # starts an exam, does not set up the computer
        "startURL": start_url(web_url, exam_id),
        "sendBrowserExamKey": True,  # the two hash headers
        # The hashes are only sent as headers by the classic engine of macOS and iOS.
        "browserWindowWebView": 1,
        "examSessionClearCookiesOnStart": True,
        "browserViewMode": 1,  # full screen
        "createNewDesktop": True,
        "allowQuit": True,
        "allowPreferencesWindow": False,
        "allowSwitchToApplications": False,
        "allowSpellCheck": False,
        "allowDictionaryLookup": False,
        "allowDownUploads": False,
        "allowBrowsingBackForward": True,
        "browserWindowAllowReload": True,
        "newBrowserWindowByLinkPolicy": 0,
        "newBrowserWindowByScriptPolicy": 0,
        "enablePrintScreen": False,
        "allowScreenSharing": False,
        "allowVirtualMachine": False,
        "showTaskBar": True,
        "showTime": True,
        "showReloadButton": True,
    }
    if quit_url:
        settings["quitURL"] = quit_url
        settings["quitURLConfirm"] = False
    return plistlib.dumps(settings, sort_keys=True), config_key(settings)


def _invalid(code: str, title: str) -> ProblemError:
    return ProblemError(422, code, title)


def _unzip(data: bytes) -> bytes:
    unpacker = zlib.decompressobj(wbits=31)
    out = unpacker.decompress(data, MAX_UNPACKED)
    if unpacker.unconsumed_tail or not unpacker.eof:
        raise ValueError("too large or cut short")
    return out


def key_of_file(data: bytes) -> str:
    """The Config Key of an uploaded .seb. 422 when it is not one, is encrypted, or would keep
    SEB from sending its keys, which would lock every candidate out."""
    not_seb = _invalid("SEB_FILE_INVALID", "Tệp không phải tệp cấu hình Safe Exam Browser")
    try:
        if data.startswith(_GZIP):
            data = _unzip(data)
        if data.startswith(_ENCRYPTED):
            raise _invalid("SEB_FILE_ENCRYPTED", "Tệp .seb đang được mã hóa")
        if data.startswith(_PLAIN):
            data = data[len(_PLAIN) :]
            if data.startswith(_GZIP):
                data = _unzip(data)
        settings = plistlib.loads(data, fmt=plistlib.FMT_XML)
        if not isinstance(settings, dict) or not isinstance(settings.get("startURL"), str):
            raise not_seb
        key = config_key(settings)
    except ProblemError:
        raise
    except Exception as exc:  # expat, plistlib and zlib each have their own, and deep nesting
        raise not_seb from exc
    if settings.get("sendBrowserExamKey") is not True:
        raise _invalid(
            "SEB_KEYS_NOT_SENT",
            'Tệp .seb chưa bật "Use Browser & Config Keys (send in HTTP header)"',
        )
    return key

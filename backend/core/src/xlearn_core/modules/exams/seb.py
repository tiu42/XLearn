"""Safe Exam Browser check (UC-10 3b, UC-11 2a). Nothing here touches AI (NFR-AI-08).

SEB 3 adds two headers to every request it sends, each the hex SHA-256 of the request's full
URL (without fragment) followed by a key:

- ``X-SafeExamBrowser-ConfigKeyHash``: with the Config Key of the .seb file the exam gave out
  (``exams.seb_config_key``);
- ``X-SafeExamBrowser-RequestHash``: with the Browser Exam Key, which also depends on the SEB
  build (``exams.seb_browser_exam_keys``, one per allowed build).

Either one, when it matches, is enough. The URL is the one SEB requested, so behind a proxy it
is rebuilt from ``XL_CORE_PUBLIC_API_URL``.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass

from fastapi import Request

from xlearn_core.common.db.models.exam import Exam
from xlearn_core.settings import get_settings

CONFIG_KEY_HEADER = "X-SafeExamBrowser-ConfigKeyHash"
REQUEST_HASH_HEADER = "X-SafeExamBrowser-RequestHash"


@dataclass(frozen=True)
class SebRequest:
    """What the check needs from a request: its URL as SEB saw it, and the two headers."""

    url: str
    config_key_hash: str | None = None
    request_hash: str | None = None

    @classmethod
    def of(cls, request: Request) -> SebRequest:
        return cls(
            url=browser_url(request),
            config_key_hash=request.headers.get(CONFIG_KEY_HEADER),
            request_hash=request.headers.get(REQUEST_HASH_HEADER),
        )


def browser_url(request: Request) -> str:
    """The request's URL as the browser sent it: the public API URL, then the path the Core
    API got (the proxy took the public prefix off) and the query."""
    public = get_settings().public_api_url
    if not public:
        return str(request.url.replace(fragment=""))
    url = public.rstrip("/") + request.url.path
    return f"{url}?{request.url.query}" if request.url.query else url


def _matches(received: str | None, url: str, key: str) -> bool:
    if not received:
        return False
    expected = hashlib.sha256((url + key).encode()).hexdigest()
    return hmac.compare_digest(received.strip().lower(), expected)


def seb_verified(exam: Exam, seb: SebRequest) -> bool:
    """True when the exam does not need SEB, or the request carries a matching hash. An exam
    that needs SEB but has no key yet lets nobody in."""
    if not exam.require_seb:
        return True
    if exam.seb_config_key and _matches(seb.config_key_hash, seb.url, exam.seb_config_key):
        return True
    return any(_matches(seb.request_hash, seb.url, key) for key in exam.seb_browser_exam_keys or ())

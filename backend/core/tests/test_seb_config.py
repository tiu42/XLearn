"""UC-20 2a, the .seb file and its Config Key."""

from __future__ import annotations

import gzip
import hashlib
import plistlib
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in
from test_course_outline_api import ok, refused
from test_course_outline_api import teach as teach
from test_exam_attempt_api import direct_url as direct_url
from test_exam_authoring_api import TEACHER, Bank, create, edit, read

from xlearn_core.modules.exams.seb_config import config_key, key_of_file
from xlearn_core.settings import get_settings

# A real file saved by SEB 2.1.4 for macOS, and the key Moodle's own tests expect for it
# (mod/quiz/accessrule/seb/tests/config_key_test.php, unencrypted_mac_001.seb).
PUBLISHED_FILE = Path(__file__).parent / "fixtures" / "seb_mac_2_1_4.seb"
PUBLISHED_KEY = "4fa9af8ec8759eb7c680752ef4ee5eaf1a860628608fccae2715d519849f9292"


def seb_file(**settings: Any) -> bytes:
    return plistlib.dumps(
        {"startURL": "https://xlearn.test/exams", "sendBrowserExamKey": True, **settings}
    )


def upload(world: World, exam_id: str, data: bytes) -> Any:
    return world.client.put(
        f"/exams/{exam_id}/seb-config", content=data, headers={"Content-Type": "application/seb"}
    )


def test_config_key_follows_the_seb_algorithm(teach: World) -> None:
    """Sorted keys, originatorVersion left out, against a published example."""
    data = PUBLISHED_FILE.read_bytes()
    settings = plistlib.loads(data)
    assert "originatorVersion" in settings
    assert config_key(settings) == PUBLISHED_KEY
    assert config_key({**settings, "originatorVersion": "other"}) == PUBLISHED_KEY
    assert config_key({**settings, "allowQuit": not settings["allowQuit"]}) != PUBLISHED_KEY

    expected = (
        r'{"a":"x\y/ế","allowWlan":true,"allowWLAN":false,"at":"2026-12-22T01:02:03+00:00",'
        r'"b":[{"c":1,"D":0.1}],"data":"AAE=","real":2}'
    )
    mixed = {
        "real": 2.0,
        "data": b"\x00\x01",
        "b": [{"D": 0.1, "c": 1}],
        "at": datetime(2026, 12, 22, 1, 2, 3),
        "allowWLAN": False,
        "allowWlan": True,
        "empty": {},
        "a": "x\\y/ế",
        "originatorVersion": "SEB",
    }
    assert config_key(mixed) == hashlib.sha256(expected.encode()).hexdigest()


def test_generated_file_opens_the_exam(teach: World, monkeypatch: pytest.MonkeyPatch) -> None:
    """A valid plist with the start URL; its key is stored in seb_config_key."""
    monkeypatch.setattr(get_settings(), "public_web_url", "https://xlearn.test/")
    plain = create(teach)
    assert plain["sebConfig"] is None
    refused(teach.client.get(f"/exams/{plain['id']}/seb-config"), 404, "NOT_FOUND")

    made = ok(edit(teach, plain["id"], requireSeb=True))  # asking for SEB is enough
    res = teach.client.get(f"/exams/{plain['id']}/seb-config")
    assert (res.status_code, res.headers["content-type"]) == (200, "application/seb")
    assert ".seb" in res.headers["content-disposition"]
    settings = plistlib.loads(res.content)
    assert settings["startURL"] == f"https://xlearn.test/exams/{plain['id']}"
    assert settings["sendBrowserExamKey"] is True
    assert made["sebConfig"]["source"] == "GENERATED"
    assert made["sebConfig"]["configKey"] == config_key(settings) == key_of_file(res.content)

    # The address that leaves SEB is part of the file, so of the key too.
    after = ok(edit(teach, plain["id"], sebQuitUrl="https://xlearn.test/xong"))
    assert after["sebConfig"]["configKey"] != made["sebConfig"]["configKey"]
    settings = plistlib.loads(teach.client.get(f"/exams/{plain['id']}/seb-config").content)
    assert settings["quitURL"] == "https://xlearn.test/xong"
    assert edit(teach, plain["id"], sebQuitUrl="javascript:alert(1)").status_code == 400


def test_an_attempt_opens_with_the_generated_key(teach: World, direct_url: None) -> None:
    """The header check of UC-11 accepts it and refuses another."""
    bank = Bank(teach, requireSeb=True)
    bank.id = bank.ready()
    key = read(teach, bank.id)["sebConfig"]["configKey"]
    sign_in(teach, EMAIL)
    path = f"/exams/{bank.id}/attempts"

    def start(key_: str) -> Any:
        digest = hashlib.sha256(f"https://testserver{path}{key_}".encode()).hexdigest()
        return teach.client.post(path, headers={"X-SafeExamBrowser-ConfigKeyHash": digest})

    refused(teach.client.post(path), 403, "SEB_REQUIRED")
    refused(start("0" * 64), 403, "SEB_REQUIRED")
    assert ok(start(key), 201)["requireSeb"] is True


def test_browser_exam_keys(teach: World, direct_url: None) -> None:
    """The third way in: a key per SEB build, typed by the instructor."""
    bank = Bank(teach, requireSeb=True, sebBrowserExamKeys=["AB" * 32])
    bank.id = bank.ready()
    assert read(teach, bank.id)["sebBrowserExamKeys"] == ["ab" * 32]
    assert edit(teach, bank.id, sebBrowserExamKeys=["ngắn"]).status_code == 400
    sign_in(teach, EMAIL)
    path = f"/exams/{bank.id}/attempts"
    digest = hashlib.sha256(f"https://testserver{path}{'ab' * 32}".encode()).hexdigest()
    ok(teach.client.post(path, headers={"X-SafeExamBrowser-RequestHash": digest}), 201)


def test_an_uploaded_file_gives_its_own_key(teach: World) -> None:
    """A file that is not a .seb is refused."""
    exam_id = create(teach, requireSeb=True)["id"]
    made = read(teach, exam_id)["sebConfig"]["configKey"]
    data = seb_file(allowQuit=False)
    after = ok(upload(teach, exam_id, data))["sebConfig"]
    assert after["source"] == "UPLOADED"
    assert after["configKey"] == config_key(plistlib.loads(data)) != made
    assert teach.client.get(f"/exams/{exam_id}/seb-config").content == data

    # The zipped form SEB's own tool saves without a password gives the same key.
    packed = gzip.compress(b"plnd" + gzip.compress(data))
    assert ok(upload(teach, exam_id, packed))["sebConfig"]["configKey"] == after["configKey"]

    for bad in (
        b"",
        b"khong phai seb",
        b"\x1f\x8bhong",
        plistlib.dumps(["a"]),
        plistlib.dumps({"allowQuit": True}),
        plistlib.dumps({"startURL": "https://x.test"}, fmt=plistlib.FMT_BINARY),
        b'<?xml version="1.0"?><!DOCTYPE p [<!ENTITY a "b">]><plist><dict/></plist>',
        b"<plist><array>" * 5000,
        gzip.compress(b" " * 6_000_000),
    ):
        refused(upload(teach, exam_id, bad), 422, "SEB_FILE_INVALID")
    refused(upload(teach, exam_id, gzip.compress(b"pswd123")), 422, "SEB_FILE_ENCRYPTED")
    refused(upload(teach, exam_id, seb_file(sendBrowserExamKey=False)), 422, "SEB_KEYS_NOT_SENT")
    refused(upload(teach, exam_id, b" " * (1024 * 1024 + 1)), 413, "SEB_FILE_TOO_LARGE")
    assert read(teach, exam_id)["sebConfig"]["configKey"] == after["configKey"]

    # An uploaded file is left alone when the exam changes, until another one is made.
    ok(edit(teach, exam_id, sebQuitUrl="https://xlearn.test/xong"))
    assert read(teach, exam_id)["sebConfig"]["source"] == "UPLOADED"
    assert ok(teach.client.post(f"/exams/{exam_id}/seb-config"))["sebConfig"]["source"] == (
        "GENERATED"
    )


def test_learners_cannot_download_it(teach: World) -> None:
    """UC-10 decision of 20/12/2026."""
    bank = Bank(teach, requireSeb=True)
    exam_id = bank.ready()
    sign_in(teach, EMAIL)
    path = f"/exams/{exam_id}/seb-config"
    refused(teach.client.get(path), 403, "FORBIDDEN")
    refused(teach.client.post(path), 403, "FORBIDDEN")
    refused(upload(teach, exam_id, seb_file()), 403, "FORBIDDEN")
    # Nor learn the key from what they can read.
    body = refused(teach.client.get(f"/exams/{exam_id}"), 403, "SEB_REQUIRED")
    assert not any("seb" in name.lower() for name in body)
    sign_in(teach, TEACHER)
    assert teach.client.get(path).status_code == 200

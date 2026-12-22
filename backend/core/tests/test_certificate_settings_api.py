"""UC-22 step 6: the company-wide certificate layout, and certificates printed with it."""

from __future__ import annotations

import io
import uuid
from typing import Any

import pytest
from course_world import ADMIN_EMAIL, EMAIL, World, sign_in
from PIL import Image
from test_certificates_api import certificate, issued
from test_course_outline_api import scalar
from test_lesson_reading_api import finish

from xlearn_core.common import storage


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    """Object storage without one."""
    stored: dict[str, bytes] = {}
    monkeypatch.setattr(storage, "upload", lambda key, data, mime: stored.update({key: data}))
    monkeypatch.setattr(storage, "download", lambda key: stored[key])
    return stored


def png(width: int = 600, height: int = 200) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (200, 30, 20, 128)).save(out, "PNG")
    return out.getvalue()


def upload(world: World, data: bytes) -> str:
    res = world.client.post("/certificate-images", content=data)
    assert res.status_code == 201, res.text
    image_id: str = res.json()["id"]
    return image_id


def save(world: World, **body: object) -> Any:
    res = world.client.put("/certificate-settings", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_admin_only(world: World) -> None:
    assert world.client.get("/certificate-settings").status_code == 403
    assert world.client.put("/certificate-settings", json={}).status_code == 403
    assert world.client.post("/certificate-images", content=png()).status_code == 403


def test_versions_and_images(world: World, admin: uuid.UUID, files: dict[str, bytes]) -> None:
    empty = world.get("/certificate-settings")
    assert empty["id"] is None and empty["logo"] is None

    big = world.client.post("/certificate-images", content=png(4000, 3000))
    assert big.status_code == 201  # scaled down
    [key] = files
    with Image.open(io.BytesIO(files[key])) as saved:
        assert saved.format == "PNG" and saved.size == (800, 600)
    assert world.client.post("/certificate-images", content=b"not an image").json()["code"] == (
        "IMAGE_UNREADABLE"
    )
    too_large = world.client.post("/certificate-images", content=b"0" * (2 * 1024 * 1024 + 1))
    assert (too_large.status_code, too_large.json()["code"]) == (413, "IMAGE_TOO_LARGE")

    logo = upload(world, png())
    first = save(world, companyName="  Công ty XL ", signerName="Lê Thu Hà", logoImageId=logo)
    assert first["companyName"] == "Công ty XL"
    assert first["logo"] == {"id": logo, "url": first["logo"]["url"]}
    second = save(world, signerName="Trần Văn B", signerTitle="Giám đốc")
    assert second["id"] != first["id"] and second["logo"] is None
    active = scalar(world, "SELECT count(*) FROM learning.certificate_settings WHERE is_active")
    assert active == 1
    unknown = world.client.put("/certificate-settings", json={"logoImageId": str(uuid.uuid4())})
    assert (unknown.status_code, unknown.json()["code"]) == (422, "UNKNOWN_IMAGE")
    actions = scalar(
        world, "SELECT count(*) FROM ops.audit_logs WHERE action = 'certificate_settings.update'"
    )
    assert actions == 2


def test_certificates_keep_the_layout_they_were_issued_with(
    world: World, admin: uuid.UUID, files: dict[str, bytes]
) -> None:
    older = certificate(world, "Cũ")
    logo = upload(world, png())
    signature = upload(world, png(300, 100))
    first = save(
        world,
        companyName="Công ty XL",
        signerName="Lê Thu Hà",
        signerTitle="Trưởng phòng Nhân sự",
        logoImageId=logo,
        signatureImageId=signature,
    )
    course = world.course("Mới", issues_certificate=True)
    [lesson] = world.lessons(course, "PUBLISHED")
    world.enroll(course)
    sign_in(world, EMAIL)
    finish(world, lesson)
    assert len(issued(world)) == 2
    settings_id = scalar(world, "SELECT settings_id FROM learning.certificates WHERE title = 'Mới'")
    assert settings_id == uuid.UUID(str(first["id"]))
    cert_id = world.get("/me/certificates", q="Mới")["items"][0]["id"]

    sign_in(world, ADMIN_EMAIL)
    save(world, companyName="Tên sau này")
    sign_in(world, EMAIL)
    layout = world.get(f"/certificates/{cert_id}")["layout"]
    assert (layout["companyName"], layout["signerName"]) == ("Công ty XL", "Lê Thu Hà")
    assert layout["logoUrl"] and layout["signatureUrl"]
    # Issued before any layout: the one in force now.
    assert world.get(f"/certificates/{older}")["layout"]["companyName"] == "Tên sau này"

    pdf = world.client.get(f"/certificates/{cert_id}/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    assert pdf.content.count(b"/Subtype /Image") >= 3  # logo, signature, QR code

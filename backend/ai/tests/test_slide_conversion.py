"""The Content Worker turning an uploaded PDF or PPTX into pages (UC-16 2d)."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from fpdf import FPDF
from PIL import Image
from pptx import Presentation

from xlearn_ai.settings import get_settings
from xlearn_ai.workers import slides
from xlearn_ai.workers.slides import Page, SlideError
from xlearn_ai.workers.transcode import Stopped


def make_pdf(path: Path, *texts: str, password: str | None = None) -> Path:
    pdf = FPDF(orientation="L", unit="pt", format=(405, 720))
    pdf.set_font("Helvetica", size=30)
    if password:
        pdf.set_encryption(owner_password="owner", user_password=password)
    for text in texts:
        pdf.add_page()
        if text:
            pdf.cell(text=text)
    path.write_bytes(bytes(pdf.output()))
    return path


def make_pptx(path: Path, *notes: str | None, hidden: int | None = None) -> Path:
    show = Presentation()
    for number, note in enumerate(notes, start=1):
        slide = show.slides.add_slide(show.slide_layouts[5])
        slide.shapes.title.text = f"Trang {number}"
        if note is not None:
            slide.notes_slide.notes_text_frame.text = note
        if number == hidden:
            slide.element.set("show", "0")
    show.save(str(path))
    return path


def convert(source: Path, folder: Path, stop: threading.Event | None = None) -> list[Page]:
    seen: list[int] = []
    pages = slides.convert(source, folder, on_progress=seen.append, stop=stop or threading.Event())
    assert seen == sorted(seen) and len(seen) == len(pages)
    return pages


def code_of(source: Path, folder: Path) -> str:
    with pytest.raises(SlideError) as caught:
        convert(source, folder)
    return caught.value.code


def test_pdf_pages_become_images_with_their_text(tmp_path: Path) -> None:
    """One image per page, in order."""
    pages = convert(make_pdf(tmp_path / "a.pdf", "First page", "Second page", ""), tmp_path)
    assert [page.text for page in pages] == ["First page", "Second page", ""]
    assert [page.notes for page in pages] == [None, None, None]
    assert len({page.image for page in pages}) == 3
    for page in pages:
        with Image.open(page.image) as image:
            assert (image.format, image.size) == ("WEBP", (1920, 1080))
    # The words are drawn: only the empty page is white all over.
    drawn = []
    for page in pages:
        with Image.open(page.image) as image:
            drawn.append(image.convert("L").getextrema()[0] < 128)
    assert drawn == [True, True, False]


def test_broken_empty_and_locked_files_are_refused(tmp_path: Path) -> None:
    """Each with its own failure code."""
    junk = tmp_path / "a.pdf"
    junk.write_bytes(b"not a document at all" * 50)
    assert code_of(junk, tmp_path) == "UNREADABLE"
    junk = tmp_path / "a.pptx"
    junk.write_bytes(b"not a document at all" * 50)
    assert code_of(junk, tmp_path) == "UNREADABLE"
    # A document of the wrong kind behind the right name.
    assert code_of(make_pdf(tmp_path / "b.pptx", "x"), tmp_path) == "UNREADABLE"

    nothing = tmp_path / "c.pdf"
    nothing.write_bytes(b"")
    assert code_of(nothing, tmp_path) == "EMPTY"
    assert code_of(make_pptx(tmp_path / "d.pptx"), tmp_path) == "EMPTY"
    assert code_of(make_pptx(tmp_path / "e.pptx", None, hidden=1), tmp_path) == "EMPTY"

    locked = make_pdf(tmp_path / "f.pdf", "Secret", password="mat-khau")
    assert code_of(locked, tmp_path) == "PASSWORD_PROTECTED"
    # Office wraps a locked file in an OLE container with a stream of this name.
    wrapped = tmp_path / "g.pptx"
    wrapped.write_bytes(slides.OLE_MAGIC + bytes(600) + "EncryptedPackage".encode("utf-16-le"))
    assert code_of(wrapped, tmp_path) == "PASSWORD_PROTECTED"
    old = tmp_path / "h.pptx"
    old.write_bytes(slides.OLE_MAGIC + bytes(600))  # a .ppt renamed
    assert code_of(old, tmp_path) == "UNREADABLE"


def test_too_many_pages(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(slides, "MAX_PAGES", 2)
    assert code_of(make_pdf(tmp_path / "a.pdf", "1", "2", "3"), tmp_path) == "TOO_MANY_PAGES"
    pptx = make_pptx(tmp_path / "a.pptx", None, None, None)
    assert code_of(pptx, tmp_path) == "TOO_MANY_PAGES"


def test_stops_when_told(tmp_path: Path) -> None:
    stop = threading.Event()
    stop.set()
    with pytest.raises(Stopped):
        convert(make_pdf(tmp_path / "a.pdf", "1"), tmp_path, stop)


def test_pptx_goes_through_libreoffice_and_keeps_its_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a stand-in converter, so that it runs without LibreOffice."""
    made: list[Path] = []

    def stand_in(source: Path, folder: Path, stop: threading.Event) -> Path:
        made.append(source)
        return make_pdf(folder / "out.pdf", "One", "Three", "Four")

    monkeypatch.setattr(slides, "office_to_pdf", stand_in)
    source = make_pptx(
        tmp_path / "a.pptx", "Chào cả lớp\nhỏi thăm", "của trang ẩn", None, "Kết", hidden=2
    )
    pages = convert(source, tmp_path)
    assert made == [source]
    # The hidden slide is in no PDF: the notes after it still go with their own page.
    assert [(page.text, page.notes) for page in pages] == [
        ("One", "Chào cả lớp\nhỏi thăm"),
        ("Three", None),
        ("Four", "Kết"),
    ]
    # Pages that do not match the slides get no notes rather than the wrong ones.
    pages = convert(make_pptx(tmp_path / "b.pptx", "Lạc"), tmp_path)
    assert [page.notes for page in pages] == [None, None, None]


def test_without_libreoffice_pptx_fails_clearly_and_pdf_still_works(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing program is no reason to retry."""
    monkeypatch.setattr(get_settings(), "soffice_path", str(tmp_path / "no-such-soffice"))
    assert not slides.has_office()
    # A SlideError is final: the worker marks the file FAILED instead of trying again.
    assert code_of(make_pptx(tmp_path / "a.pptx", "x"), tmp_path) == "CONVERTER_MISSING"
    assert len(convert(make_pdf(tmp_path / "a.pdf", "Works"), tmp_path)) == 1

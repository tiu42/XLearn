"""Turning an uploaded PDF or PPTX into the pages of a slide lesson (UC-16 2d, Q-59): one image
per page, its text, and the speaker notes of a PPTX. LibreOffice makes a PDF of a PPTX first, so
animations, sound and video are lost.

All of it blocks: call it from a thread. PDFium is not thread-safe: one file at a time.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
import threading
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
from pptx import Presentation

from xlearn_ai.settings import get_settings
from xlearn_ai.workers.transcode import Stopped

logger = logging.getLogger("xlearn_ai.slides")

MAX_PAGES = 300
IMAGE_SIDE = 1920  # the longer side, in pixels
OFFICE_SECONDS = 300
MAX_UNPACKED_BYTES = 1024**3  # a PPTX is a zip, which may hold far more than its size says
OLE_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")
PDF_PASSWORD_ERROR = 4  # FPDF_ERR_PASSWORD


class SlideError(Exception):
    """The file cannot become slides, however often it is tried. ``code`` tells why."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Page:
    image: Path  # WebP
    text: str
    notes: str | None


def convert(
    source: Path, folder: Path, *, on_progress: Callable[[int], None], stop: threading.Event
) -> list[Page]:
    if source.stat().st_size == 0:
        raise SlideError("EMPTY")
    if source.suffix.lower() != ".pptx":
        return _pages(source, folder, None, on_progress, stop)
    notes = speaker_notes(source)
    if not notes:
        raise SlideError("EMPTY")
    if len(notes) > MAX_PAGES:
        raise SlideError("TOO_MANY_PAGES")
    pdf = office_to_pdf(source, folder, stop)
    return _pages(pdf, folder, notes, on_progress, stop)


def has_office() -> bool:
    return shutil.which(get_settings().soffice_path) is not None


def office_to_pdf(source: Path, folder: Path, stop: threading.Event) -> Path:
    if not has_office():
        logger.error("LibreOffice not found: PPTX files are refused (see XL_AI_SOFFICE_PATH)")
        raise SlideError("CONVERTER_MISSING")
    command = [get_settings().soffice_path, "--headless", "--norestore"]
    # Its own profile: two LibreOffice sharing one refuse to run at the same time.
    command.append(f"-env:UserInstallation={(folder / 'profile').resolve().as_uri()}")
    command += ["--convert-to", "pdf", "--outdir", str(folder), str(source)]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as office:
        deadline = time.monotonic() + OFFICE_SECONDS
        try:
            while office.poll() is None:
                if stop.wait(0.2):
                    raise Stopped
                if time.monotonic() > deadline:
                    raise TimeoutError("LibreOffice took too long")
        finally:
            if office.poll() is None:
                office.kill()
    target = folder / f"{source.stem}.pdf"
    if not target.exists():  # it exits with 0 when it fails, too
        raise RuntimeError(f"LibreOffice made no PDF (exit code {office.returncode})")
    return target


def speaker_notes(source: Path) -> list[str | None]:
    """Of each slide that is shown: hidden ones are not in the PDF."""
    with source.open("rb") as file:
        if file.read(len(OLE_MAGIC)) == OLE_MAGIC:
            # A PPTX with a password is wrapped in this older format, which a .ppt is too.
            file.seek(0)
            locked = "EncryptedPackage".encode("utf-16-le") in file.read()
            raise SlideError("PASSWORD_PROTECTED" if locked else "UNREADABLE")
    try:
        with zipfile.ZipFile(source) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise SlideError("UNREADABLE")
        shown = [s for s in Presentation(str(source)).slides if s.element.get("show") != "0"]
        return [
            _clean(slide.notes_slide.notes_text_frame.text)
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None
            else None
            for slide in shown
        ]
    except SlideError:
        raise
    except Exception as exc:  # python-pptx lets whatever a broken file causes through
        raise SlideError("UNREADABLE") from exc


def _clean(text: str) -> str:
    """What PostgreSQL and JSON take: no NUL, no half of a character."""
    text = text.replace("\x00", "").replace("\ufffe", "").replace("\r\n", "\n")
    return text.encode("utf-8", "ignore").decode("utf-8").strip()


def _pages(
    pdf: Path,
    folder: Path,
    notes: list[str | None] | None,
    on_progress: Callable[[int], None],
    stop: threading.Event,
) -> list[Page]:
    try:
        document = pdfium.PdfDocument(pdf)
    except pdfium.PdfiumError as exc:
        locked = getattr(exc, "err_code", None) == PDF_PASSWORD_ERROR
        raise SlideError("PASSWORD_PROTECTED" if locked else "UNREADABLE") from exc
    try:
        count = len(document)
        if count == 0:
            raise SlideError("EMPTY")
        if count > MAX_PAGES:
            raise SlideError("TOO_MANY_PAGES")
        if notes is not None and len(notes) != count:
            # Better none than notes beside the wrong page.
            logger.warning("%s slides became %s pages: notes left out", len(notes), count)
            notes = None
        pages = []
        for index in range(count):
            if stop.is_set():
                raise Stopped
            image = folder / f"page-{index + 1}.webp"
            text = _draw(document, index, image)
            pages.append(Page(image, text, (notes[index] or None) if notes else None))
            on_progress(min(99, (index + 1) * 100 // count))
        return pages
    except pdfium.PdfiumError as exc:
        raise SlideError("UNREADABLE") from exc
    finally:
        document.close()


def _draw(document: pdfium.PdfDocument, index: int, target: Path) -> str:
    """Writes the image of a page; returns its text."""
    page = document[index]
    try:
        longer = max(page.get_size())
        if not math.isfinite(longer) or longer <= 0:
            raise SlideError("UNREADABLE")
        bitmap = page.render(scale=IMAGE_SIDE / longer)
        try:
            bitmap.to_pil().convert("RGB").save(target, "WEBP", quality=85)
        finally:
            bitmap.close()
        words = page.get_textpage()
        try:
            return _clean(words.get_text_bounded())
        finally:
            words.close()
    finally:
        page.close()

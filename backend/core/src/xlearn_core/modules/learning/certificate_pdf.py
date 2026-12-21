"""The certificate as a PDF (UC-14 step 3), drawn when asked for.

Not built by the Core Worker and kept in object storage as 9.x planned (21/12/2026): the
layout is fixed in code (7.3 certificate_settings) and everything printed is stored on the
certificate (title and holder name are copied at issue time), so drawing it again gives the
same paper. The company-wide logo and signer (UC-22 step 6) are not printed until
certificate_settings exists. No digital signature: the QR code opens the verification page.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import segno
from fpdf import FPDF

from xlearn_core.common.due import VIETNAM

ASSETS = Path(__file__).resolve().parents[2] / "assets"
FONT = "BeVietnamPro"
MEDIUM = "BeVietnamProMedium"

# Design tokens (Figma 318:18911).
BRAND = (0xD9, 0x2D, 0x20)
TEXT_BRAND = (0xB4, 0x23, 0x18)
BORDER_BRAND = (0xFE, 0xCD, 0xCA)
TEXT = (0x1C, 0x1A, 0x17)
TEXT_SECONDARY = (0x4A, 0x46, 0x40)
TEXT_MUTED = (0x6E, 0x69, 0x62)
GREY_SEAL = (0x6E, 0x69, 0x62)
WHITE = (0xFF, 0xFF, 0xFF)

PT = 25.4 / 72  # mm per point


@dataclass(frozen=True)
class CertificatePaper:
    holder_name: str
    title: str
    from_exam: bool
    issued_at: datetime
    expires_at: datetime | None
    expired: bool
    verification_code: str
    verify_url: str
    # "92/100": only for an exam whose results are published.
    score: str | None = None


def day(at: datetime) -> str:
    return at.astimezone(VIETNAM).strftime("%d/%m/%Y")


def grouped_code(code: str) -> str:
    """ABCD-EFGH-IJKL-MNOP, as the web shows it."""
    return "-".join(code[i : i + 4] for i in range(0, len(code), 4))


def file_name(title: str) -> str:
    """chung-chi-an-toan-thong-tin-co-ban.pdf: plain ASCII for every browser."""
    bare = unicodedata.normalize("NFD", title.replace("đ", "d").replace("Đ", "D"))
    bare = "".join(c for c in bare if not unicodedata.combining(c)).lower()
    slug = re.sub(r"[^a-z0-9]+", "-", bare).strip("-")[:80].rstrip("-")
    return f"chung-chi-{slug}.pdf" if slug else "chung-chi.pdf"


def render(paper: CertificatePaper) -> bytes:
    """A4 landscape, laid out as the preview of SCR-L21."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_margins(0, 0, 0)
    pdf.add_font(FONT, "", ASSETS / "fonts" / "BeVietnamPro-Regular.ttf")
    pdf.add_font(FONT, "B", ASSETS / "fonts" / "BeVietnamPro-SemiBold.ttf")
    pdf.add_font(MEDIUM, "", ASSETS / "fonts" / "BeVietnamPro-Medium.ttf")
    pdf.set_title(f"Chứng chỉ - {paper.title}")
    pdf.set_author("XLearn")
    pdf.set_creator("XLearn")
    pdf.set_creation_date(paper.issued_at)
    pdf.add_page()

    width, height = pdf.w, pdf.h
    # Inner border, 2 px of brand-subtle red.
    pdf.set_draw_color(*BORDER_BRAND)
    pdf.set_line_width(0.8)
    pdf.rect(14, 14, width - 28, height - 28, round_corners=True, corner_radius=3)

    def line(
        text: str,
        y: float,
        size: float,
        color: tuple[int, int, int],
        font: str = FONT,
        style: str = "",
        spacing: float = 0,
    ) -> None:
        pdf.set_font(font, style, size)
        pdf.set_text_color(*color)
        pdf.set_char_spacing(spacing)
        pdf.set_xy(30, y)
        pdf.cell(width - 60, size * PT * 1.3, text, align="C")
        pdf.set_char_spacing(0)

    pdf.image(str(ASSETS / "logo-icon.svg"), x=width / 2 - 8, y=30, w=16, h=16)
    line("CHỨNG CHỈ HOÀN THÀNH", 52, 13, TEXT_BRAND, style="B", spacing=1.6)
    line("Chứng nhận", 64, 14, TEXT_SECONDARY)
    holder_size = 40.0 if len(paper.holder_name) <= 32 else 30.0
    line(paper.holder_name, 74, holder_size, TEXT, style="B")
    line("đã đạt kỳ thi" if paper.from_exam else "đã hoàn thành khóa học", 96, 14, TEXT_SECONDARY)
    # Long titles shrink rather than run past the border.
    title_size = 22.0
    pdf.set_font(FONT, "B", title_size)
    while title_size > 12 and pdf.get_string_width(paper.title) > width - 70:
        title_size -= 1
        pdf.set_font(FONT, "B", title_size)
    line(paper.title, 106, title_size, TEXT, style="B")
    if paper.score:
        line(f"với {paper.score} điểm", 119, 13, TEXT_SECONDARY)

    # Footer: dates and code on the left, the seal in the middle, the QR code on the right.
    left, bottom = 34, height - 30

    def label_value(y: float, label: str, value: str) -> None:
        pdf.set_xy(left, y)
        pdf.set_font(MEDIUM, "", 10)
        pdf.set_text_color(*TEXT_MUTED)
        pdf.cell(90, 5, label)
        pdf.set_xy(left, y + 5)
        pdf.set_font(FONT, "B", 12)
        pdf.set_text_color(*TEXT)
        pdf.cell(90, 6, value)

    label_value(bottom - 40, "Ngày cấp", day(paper.issued_at))
    label_value(
        bottom - 26,
        "Hiệu lực đến",
        day(paper.expires_at) if paper.expires_at else "Không thời hạn",
    )
    pdf.set_xy(left, bottom - 10)
    pdf.set_font(FONT, "", 10)
    pdf.set_text_color(*TEXT_SECONDARY)
    pdf.cell(110, 5, f"Mã xác minh: {grouped_code(paper.verification_code)}")

    cx, cy, r = width / 2, bottom - 16, 11
    pdf.set_fill_color(*(GREY_SEAL if paper.expired else BRAND))
    pdf.circle(x=cx, y=cy, radius=r, style="F")
    pdf.set_draw_color(*WHITE)
    pdf.set_line_width(1.4)
    with pdf.local_context(stroke_cap_style="ROUND", stroke_join_style="ROUND"):
        pdf.polyline([(cx - 4.6, cy + 0.2), (cx - 1.4, cy + 3.4), (cx + 4.8, cy - 3.2)])

    qr = segno.make(paper.verify_url, error="m")
    png = io.BytesIO()
    qr.save(png, kind="png", scale=8, border=0)
    size = 26
    right = width - 34
    pdf.image(png, x=right - size, y=bottom - size - 8, w=size, h=size)
    pdf.set_xy(right - 70, bottom - 6)
    pdf.set_font(FONT, "", 9)
    pdf.set_text_color(*TEXT_MUTED)
    pdf.cell(70, 5, "Quét mã để xác minh chứng chỉ", align="R")

    return bytes(pdf.output())

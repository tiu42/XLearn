"""Excel exports (UC-21 step 5): a workbook of plain sheets, written in memory, and the
response that downloads it. Every export of personal data also writes an audit entry; that is
the caller's, since only it knows what was exported."""

from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import quote

import xlsxwriter
from fastapi.responses import Response

from xlearn_core.common.due import VIETNAM

MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Cell = str | int | float | Decimal | date | datetime | bool | None


@dataclass(frozen=True)
class Sheet:
    name: str  # ≤ 31 characters
    headers: Sequence[str]
    rows: Sequence[Sequence[Cell]]
    widths: Sequence[int] = ()


def workbook(sheets: Sequence[Sheet]) -> bytes:
    out = io.BytesIO()
    book = xlsxwriter.Workbook(out, {"in_memory": True, "remove_timezone": True})
    bold = book.add_format({"bold": True, "bg_color": "#F2F2F2", "border": 1})
    day = book.add_format({"num_format": "dd/mm/yyyy"})
    moment = book.add_format({"num_format": "dd/mm/yyyy hh:mm"})
    for sheet in sheets:
        page = book.add_worksheet(sheet.name[:31])
        page.write_row(0, 0, list(sheet.headers), bold)
        page.freeze_panes(1, 0)
        for i, width in enumerate(sheet.widths):
            page.set_column(i, i, width)
        for r, row in enumerate(sheet.rows, start=1):
            for c, value in enumerate(row):
                if isinstance(value, datetime):
                    # Vietnam time, as the screens show it.
                    page.write_datetime(r, c, value.astimezone(VIETNAM), moment)
                elif isinstance(value, date):
                    page.write_datetime(r, c, datetime(value.year, value.month, value.day), day)
                elif isinstance(value, Decimal):
                    page.write_number(r, c, float(value))
                elif value is None:
                    page.write_blank(r, c, None)
                else:
                    page.write(r, c, value)
        if sheet.rows:
            page.autofilter(0, 0, len(sheet.rows), len(sheet.headers) - 1)
    book.close()
    return out.getvalue()


def download(content: bytes, title: str) -> Response:
    """``title`` without extension; the ASCII fallback drops accents (RFC 6266)."""
    name = f"{title}.xlsx"
    ascii_name = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    ascii_name = re.sub(r"[^A-Za-z0-9._ -]+", "", ascii_name.encode("ascii", "ignore").decode())
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"
    return Response(content, media_type=MEDIA_TYPE, headers={"Content-Disposition": disposition})

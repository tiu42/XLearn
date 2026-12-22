"""Captions of a video file (UC-05, UC-16 2a): reading a WebVTT or SRT file into cues, storing
them on the media asset and giving them out. Captions belong to the file, not the lesson."""

from __future__ import annotations

import re
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from xlearn_core.common.db.models.content import Transcript, TranscriptCue, TranscriptStatus
from xlearn_shared.ids import uuid7

MAX_BYTES = 2 * 1024 * 1024
MAX_CUES = 20_000
MAX_CUE_CHARS = 1_000
LANGUAGE = "vi"

# 01:02:03.456, 02:03.456, 01:02:03,456 (SRT); the hours may have more than two digits.
_TIME = r"(?:(\d+):)?([0-5]?\d):([0-5]\d)[.,](\d{1,3})"
_TIMING = re.compile(rf"^\s*{_TIME}\s*-->\s*{_TIME}")
_TAG = re.compile(r"<[^>]*>|\{\\[^}]*\}")


class CaptionsError(ValueError):
    pass


@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int
    text: str


@dataclass(frozen=True)
class CaptionsInfo:
    cue_count: int
    file_name: str | None
    updated_at: datetime


def parse(data: bytes) -> list[Cue]:
    """The cues of a WebVTT or SRT file, in order; numbers, notes, styles and tags left out.
    Raises CaptionsError when nothing usable is there."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CaptionsError("not UTF-8") from exc
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cues: list[Cue] = []
    i = 0
    while i < len(lines):
        timing = _TIMING.match(lines[i])
        i += 1
        if not timing:
            continue
        start, end = _ms(*timing.groups()[:4]), _ms(*timing.groups()[4:])
        words: list[str] = []
        while i < len(lines) and lines[i].strip():
            words.append(_TAG.sub("", lines[i]).strip())
            i += 1
        said = "\n".join(w for w in words if w)[:MAX_CUE_CHARS]
        if said and end > start:
            cues.append(Cue(start, end, said))
            if len(cues) > MAX_CUES:
                raise CaptionsError("too many cues")
    if not cues:
        raise CaptionsError("no cues")
    return sorted(cues, key=lambda cue: (cue.start_ms, cue.end_ms))


def _ms(hours: str | None, minutes: str, seconds: str, fraction: str) -> int:
    return (int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)) * 1000 + int(
        fraction.ljust(3, "0")
    )


async def replace(
    db: AsyncSession,
    media_id: uuid.UUID,
    cues: list[Cue],
    *,
    file_name: str | None,
    user_id: uuid.UUID,
) -> None:
    """The captions of the file, instead of any it had."""
    transcript: Transcript | None = await db.scalar(
        select(Transcript)
        .where(Transcript.media_asset_id == media_id, Transcript.language == LANGUAGE)
        .with_for_update()
    )
    if transcript is None:
        transcript = Transcript(
            id=uuid7(), media_asset_id=media_id, language=LANGUAGE, version=1, created_by=user_id
        )
        db.add(transcript)
    else:
        transcript.version += 1
        await db.execute(delete(TranscriptCue).where(TranscriptCue.transcript_id == transcript.id))
    transcript.status = TranscriptStatus.UPLOADED
    transcript.source_filename = file_name
    transcript.updated_at = func.now()
    await db.flush()
    db.add_all(
        TranscriptCue(
            transcript_id=transcript.id, start_ms=cue.start_ms, end_ms=cue.end_ms, text=cue.text
        )
        for cue in cues
    )
    await db.flush()


async def remove(db: AsyncSession, media_id: uuid.UUID) -> None:
    await db.execute(delete(Transcript).where(Transcript.media_asset_id == media_id))


async def cues_of(db: AsyncSession, media_id: uuid.UUID) -> list[Cue]:
    rows = await db.execute(
        select(TranscriptCue.start_ms, TranscriptCue.end_ms, TranscriptCue.text)
        .join(Transcript, Transcript.id == TranscriptCue.transcript_id)
        .where(Transcript.media_asset_id == media_id, Transcript.language == LANGUAGE)
        .order_by(TranscriptCue.start_ms, TranscriptCue.id)
    )
    return [Cue(start, end, text) for start, end, text in rows]


async def infos(
    db: AsyncSession, media_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, CaptionsInfo]:
    """What the editor shows of each file's captions; files without any are left out."""
    if not media_ids:
        return {}
    rows = await db.execute(
        select(
            Transcript.media_asset_id,
            Transcript.source_filename,
            Transcript.updated_at,
            func.count(TranscriptCue.id),
        )
        .join(TranscriptCue, TranscriptCue.transcript_id == Transcript.id)
        .where(Transcript.media_asset_id.in_(media_ids), Transcript.language == LANGUAGE)
        .group_by(Transcript.id)
    )
    return {
        media_id: CaptionsInfo(cue_count=count, file_name=name, updated_at=updated)
        for media_id, name, updated, count in rows
    }

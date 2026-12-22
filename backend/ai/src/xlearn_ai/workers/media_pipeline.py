"""Processing uploaded videos (9.6, UC-16 2a) and slide files (UC-16 2d).

Jobs are the rows of content.media_assets that are PROCESSING, taken one at a time with SKIP
LOCKED: there is no outbox or Redis stream yet. A worker holds a job by its lease, which it
renews while it works; processing_attempts tells its turn from a later one, so a worker that lost
the job cannot write over the next one's result. A slide file waits until it belongs to the draft
deck of a lesson, which gets its pages.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
import tempfile
import threading
import uuid
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from xlearn_ai import storage
from xlearn_ai.settings import get_settings
from xlearn_ai.workers import slides
from xlearn_ai.workers.slides import SlideError
from xlearn_ai.workers.transcode import Stopped, VideoError, transcode
from xlearn_shared.ids import uuid7

logger = logging.getLogger("xlearn_ai.media_pipeline")

MAX_ATTEMPTS = 3
IDLE_SECONDS = 3.0
RENEW_SECONDS = 2.0
CLEANUP_SECONDS = 3600.0
KINDS = ("VIDEO", "DOCUMENT")

GIVE_UP = text("""
    UPDATE content.media_assets
    SET status = 'FAILED', failure_code = 'PROCESSING_FAILED', processing_lease_until = NULL,
        updated_at = now()
    WHERE status = 'PROCESSING' AND processing_attempts >= :max
        AND (processing_lease_until IS NULL OR processing_lease_until < now())
""")
CLAIM = text("""
    UPDATE content.media_assets
    SET processing_attempts = processing_attempts + 1, processing_pct = 0,
        processing_lease_until = now() + interval '2 minutes', updated_at = now()
    WHERE id = (
        SELECT id FROM content.media_assets AS m
        WHERE CAST(kind AS text) = ANY(:kinds) AND status = 'PROCESSING'
            AND (processing_lease_until IS NULL OR processing_lease_until < now())
            AND (kind = 'VIDEO' OR EXISTS (
                SELECT 1 FROM content.slide_decks
                WHERE source_media_asset_id = m.id AND status = 'DRAFT'
            ))
        ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
    )
    RETURNING id, storage_key, processing_attempts, CAST(kind AS text), uploaded_by
""")
OLD_UPLOADS = text("""
    SELECT id, storage_key, upload_id FROM content.media_assets
    WHERE status = 'UPLOADING' AND upload_id IS NOT NULL
        AND created_at < now() - interval '24 hours'
""")
EXPIRE_UPLOAD = text("""
    UPDATE content.media_assets
    SET status = 'FAILED', failure_code = 'UPLOAD_EXPIRED', upload_id = NULL, updated_at = now()
    WHERE id = :id AND status = 'UPLOADING'
""")
READY = "status = 'READY', processing_pct = 100, processing_lease_until = NULL, failure_code = NULL"
EMPTY_DECKS = text("""
    SELECT id FROM content.slide_decks AS d
    WHERE source_media_asset_id = :id AND status = 'DRAFT'
        AND NOT EXISTS (SELECT 1 FROM content.slides WHERE deck_id = d.id)
""")
ADD_IMAGE = text("""
    INSERT INTO content.media_assets
        (id, kind, storage_key, mime_type, size_bytes, status, uploaded_by)
    VALUES (:id, 'IMAGE', :key, 'image/webp', :size, 'READY', :by)
""")
ADD_SLIDE = text("""
    INSERT INTO content.slides
        (id, deck_id, position, text_content, speaker_notes, image_media_asset_id)
    VALUES (:id, :deck, :position, :text, :notes, :image)
""")


@dataclass
class Job:
    id: uuid.UUID
    storage_key: str
    attempt: int
    kind: str
    uploaded_by: uuid.UUID
    pct: int = 0
    stop: threading.Event = field(default_factory=threading.Event)


@dataclass(frozen=True)
class DonePage:
    """A page whose image is in object storage."""

    key: str
    size: int
    text: str
    notes: str | None


async def claim(engine: AsyncEngine, kinds: Collection[str] = KINDS) -> Job | None:
    """The oldest file waiting, or left behind by a worker that died."""
    async with engine.begin() as conn:
        await conn.execute(GIVE_UP, {"max": MAX_ATTEMPTS})
        row = (await conn.execute(CLAIM, {"kinds": list(kinds)})).first()
    return Job(*row) if row else None


async def _set(conn: AsyncConnection, job: Job, changes: str, **values: object) -> bool:
    """False when the job is no longer this worker's."""
    done = await conn.execute(
        text(
            f"UPDATE content.media_assets SET {changes}, updated_at = now()"
            " WHERE id = :id AND status = 'PROCESSING' AND processing_attempts = :attempt"
        ),
        {"id": job.id, "attempt": job.attempt, **values},
    )
    return done.rowcount == 1


async def _update(engine: AsyncEngine, job: Job, changes: str, **values: object) -> bool:
    async with engine.begin() as conn:
        return await _set(conn, job, changes, **values)


async def _renew(engine: AsyncEngine, job: Job) -> None:
    while True:
        await asyncio.sleep(RENEW_SECONDS)
        try:
            mine = await _update(
                engine,
                job,
                "processing_pct = :pct, processing_lease_until = now() + interval '2 minutes'",
                pct=job.pct,
            )
        except Exception:  # the lease outlives a short outage of the database
            logger.warning("Could not renew %s", job.id, exc_info=True)
            continue
        if not mine:
            job.stop.set()
            return


def _process_video(job: Job) -> tuple[str, int]:
    """Blocking. Returns where the MP4 is and its length."""

    def on_progress(pct: int) -> None:
        job.pct = pct

    with tempfile.TemporaryDirectory(prefix="xlearn-video-") as folder:
        source = Path(folder) / f"source{Path(job.storage_key).suffix}"
        target = Path(folder) / "video.mp4"
        storage.download(job.storage_key, source)
        duration_ms = transcode(source, target, on_progress=on_progress, stop=job.stop)
        if job.stop.is_set():
            raise Stopped
        key = f"videos/{job.id}/play-{job.attempt}.mp4"
        storage.upload(target, key, "video/mp4")
        return key, duration_ms


def _process_slides(job: Job) -> list[DonePage]:
    """Blocking."""

    def on_progress(pct: int) -> None:
        job.pct = pct

    with tempfile.TemporaryDirectory(prefix="xlearn-slides-") as folder:
        source = Path(folder) / f"source{Path(job.storage_key).suffix}"
        storage.download(job.storage_key, source)
        done = []
        pages = slides.convert(source, Path(folder), on_progress=on_progress, stop=job.stop)
        for number, page in enumerate(pages, start=1):
            if job.stop.is_set():
                raise Stopped
            key = f"slides/{job.id}/{job.attempt}/{number}.webp"
            storage.upload(page.image, key, "image/webp")
            done.append(DonePage(key, page.image.stat().st_size, page.text, page.notes))
        return done


async def _finish_video(engine: AsyncEngine, job: Job) -> None:
    key, duration_ms = await asyncio.to_thread(_process_video, job)
    await _update(
        engine,
        job,
        f"{READY}, playback_key = :key, duration_ms = :duration",
        key=key,
        duration=duration_ms,
    )


async def _finish_slides(engine: AsyncEngine, job: Job) -> None:
    """The file is ready together with the pages of its decks, or not at all."""
    pages = await asyncio.to_thread(_process_slides, job)
    images = [(uuid7(), page) for page in pages]
    async with engine.begin() as conn:
        if not await _set(conn, job, READY):
            raise Stopped
        await conn.execute(
            ADD_IMAGE,
            [
                {"id": id_, "key": page.key, "size": page.size, "by": job.uploaded_by}
                for id_, page in images
            ],
        )
        for deck_id in (await conn.scalars(EMPTY_DECKS, {"id": job.id})).all():
            await conn.execute(
                ADD_SLIDE,
                [
                    {
                        "id": uuid7(),
                        "deck": deck_id,
                        "position": number,
                        "text": page.text,
                        "notes": page.notes,
                        "image": id_,
                    }
                    for number, (id_, page) in enumerate(images, start=1)
                ],
            )


async def run_job(engine: AsyncEngine, job: Job) -> None:
    renewing = asyncio.create_task(_renew(engine, job))
    try:
        try:
            await (_finish_video if job.kind == "VIDEO" else _finish_slides)(engine, job)
        finally:
            job.stop.set()  # when canceled, the thread ends by itself
            renewing.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await renewing
        logger.info("%s %s is ready", job.kind, job.id)
    except Stopped:
        logger.warning("%s %s was taken over", job.kind, job.id)
    except (VideoError, SlideError) as exc:
        logger.info("%s %s refused: %s", job.kind, job.id, exc.code)
        await _update(
            engine,
            job,
            "status = 'FAILED', failure_code = :code, processing_lease_until = NULL",
            code=exc.code,
        )
    except Exception:
        # Tried again a little later; claim() gives up after MAX_ATTEMPTS.
        logger.exception("%s %s failed (attempt %s)", job.kind, job.id, job.attempt)
        await _update(engine, job, "processing_lease_until = now() + interval '10 seconds'")


async def drop_old_uploads(engine: AsyncEngine) -> None:
    """Uploads nobody finished: their parts take up room until they are aborted."""
    async with engine.connect() as conn:
        rows = (await conn.execute(OLD_UPLOADS)).all()
    for id_, key, upload_id in rows:
        await asyncio.to_thread(storage.abort_upload, key, upload_id)
        async with engine.begin() as conn:
            await conn.execute(EXPIRE_UPLOAD, {"id": id_})


def has_ffmpeg() -> bool:
    s = get_settings()
    return all(shutil.which(path) for path in (s.ffmpeg_path, s.ffprobe_path))


async def run(engine: AsyncEngine) -> None:
    """Until canceled."""
    kinds: Collection[str] = KINDS
    if not has_ffmpeg():
        logger.error("FFmpeg not found: uploaded videos wait (see XL_AI_FFMPEG_PATH)")
        kinds = ("DOCUMENT",)
    if not slides.has_office():
        logger.warning("LibreOffice not found: only PDF slides work (see XL_AI_SOFFICE_PATH)")
    clock = asyncio.get_running_loop().time
    next_cleanup = clock()
    while True:
        try:
            if clock() >= next_cleanup:
                next_cleanup = clock() + CLEANUP_SECONDS
                await drop_old_uploads(engine)
            job = await claim(engine, kinds)
            if job is not None:
                await run_job(engine, job)
                continue
        except Exception:  # the database or the storage is down: try again later
            logger.exception("Media pipeline")
        await asyncio.sleep(IDLE_SECONDS)

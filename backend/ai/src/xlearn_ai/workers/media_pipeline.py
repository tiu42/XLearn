"""Processing uploaded videos (9.6, UC-16 2a).

Jobs are the rows of content.media_assets that are PROCESSING, taken one at a time with SKIP
LOCKED: there is no outbox or Redis stream yet. A worker holds a job by its lease, which it
renews while it works; processing_attempts tells its turn from a later one, so a worker that lost
the job cannot write over the next one's result.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from xlearn_ai import storage
from xlearn_ai.settings import get_settings
from xlearn_ai.workers.transcode import Stopped, VideoError, transcode

logger = logging.getLogger("xlearn_ai.media_pipeline")

MAX_ATTEMPTS = 3
IDLE_SECONDS = 3.0
RENEW_SECONDS = 2.0
CLEANUP_SECONDS = 3600.0

GIVE_UP = text("""
    UPDATE content.media_assets
    SET status = 'FAILED', failure_code = 'PROCESSING_FAILED', processing_lease_until = NULL,
        updated_at = now()
    WHERE kind = 'VIDEO' AND status = 'PROCESSING' AND processing_attempts >= :max
        AND (processing_lease_until IS NULL OR processing_lease_until < now())
""")
CLAIM = text("""
    UPDATE content.media_assets
    SET processing_attempts = processing_attempts + 1, processing_pct = 0,
        processing_lease_until = now() + interval '2 minutes', updated_at = now()
    WHERE id = (
        SELECT id FROM content.media_assets
        WHERE kind = 'VIDEO' AND status = 'PROCESSING'
            AND (processing_lease_until IS NULL OR processing_lease_until < now())
        ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED
    )
    RETURNING id, storage_key, processing_attempts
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


@dataclass
class Job:
    id: uuid.UUID
    storage_key: str
    attempt: int
    pct: int = 0
    stop: threading.Event = field(default_factory=threading.Event)


async def claim(engine: AsyncEngine) -> Job | None:
    """The oldest video waiting, or left behind by a worker that died."""
    async with engine.begin() as conn:
        await conn.execute(GIVE_UP, {"max": MAX_ATTEMPTS})
        row = (await conn.execute(CLAIM)).first()
    return Job(row[0], row[1], row[2]) if row else None


async def _update(engine: AsyncEngine, job: Job, changes: str, **values: object) -> bool:
    """False when the job is no longer this worker's."""
    async with engine.begin() as conn:
        done = await conn.execute(
            text(
                f"UPDATE content.media_assets SET {changes}, updated_at = now()"
                " WHERE id = :id AND status = 'PROCESSING' AND processing_attempts = :attempt"
            ),
            {"id": job.id, "attempt": job.attempt, **values},
        )
    return done.rowcount == 1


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


def _process(job: Job) -> tuple[str, int]:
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


async def run_job(engine: AsyncEngine, job: Job) -> None:
    renewing = asyncio.create_task(_renew(engine, job))
    try:
        try:
            key, duration_ms = await asyncio.to_thread(_process, job)
        finally:
            job.stop.set()  # when canceled, the thread ends by itself
            renewing.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await renewing
        await _update(
            engine,
            job,
            "status = 'READY', playback_key = :key, duration_ms = :duration, processing_pct = 100,"
            " processing_lease_until = NULL, failure_code = NULL",
            key=key,
            duration=duration_ms,
        )
        logger.info("Video %s is ready", job.id)
    except Stopped:
        logger.warning("Video %s was taken over", job.id)
    except VideoError as exc:
        logger.info("Video %s refused: %s", job.id, exc.code)
        await _update(
            engine,
            job,
            "status = 'FAILED', failure_code = :code, processing_lease_until = NULL",
            code=exc.code,
        )
    except Exception:
        # Tried again a little later; claim() gives up after MAX_ATTEMPTS.
        logger.exception("Video %s failed (attempt %s)", job.id, job.attempt)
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
    if not has_ffmpeg():
        logger.error("FFmpeg not found: uploaded videos wait (see XL_AI_FFMPEG_PATH)")
        return
    clock = asyncio.get_running_loop().time
    next_cleanup = clock()
    while True:
        try:
            if clock() >= next_cleanup:
                next_cleanup = clock() + CLEANUP_SECONDS
                await drop_old_uploads(engine)
            job = await claim(engine)
            if job is not None:
                await run_job(engine, job)
                continue
        except Exception:  # the database or the storage is down: try again later
            logger.exception("Media pipeline")
        await asyncio.sleep(IDLE_SECONDS)

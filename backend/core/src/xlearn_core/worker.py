"""Core Worker entrypoint: ``python -m xlearn_core.worker`` (10.3).

Runs the jobs of ``xlearn_core.jobs`` in a loop, each at its own interval. A job that fails is
logged and tried again at its next turn; one job never stops the others.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from xlearn_core.common.db.session import dispose_engine, session_factory
from xlearn_core.common.due import today_in_vietnam
from xlearn_core.common.redis import get_redis
from xlearn_core.jobs import attempt_expiry, due_reminders

logger = logging.getLogger("xlearn_core.worker")

TICK_SECONDS = 5


@dataclass
class Job:
    name: str
    every_seconds: int
    run: Callable[[], Awaitable[int]]
    next_at: float = 0.0


def jobs() -> list[Job]:
    sessions, redis = session_factory(), get_redis()
    return [
        Job("attempt_expiry", 30, lambda: attempt_expiry.run(sessions, redis, datetime.now(UTC))),
        # Hourly: a reminder lands on its day even if the worker was down for a while.
        Job("due_reminders", 3600, lambda: due_reminders.run(sessions, today_in_vietnam())),
    ]


async def run() -> None:
    planned = jobs()
    logger.info("Core Worker started: %s", ", ".join(job.name for job in planned))
    loop = asyncio.get_running_loop()
    try:
        while True:
            for job in planned:
                if loop.time() < job.next_at:
                    continue
                job.next_at = loop.time() + job.every_seconds
                try:
                    if done := await job.run():
                        logger.info("%s: %d done", job.name, done)
                except Exception:
                    logger.exception("%s failed; trying again later", job.name)
            await asyncio.sleep(TICK_SECONDS)
    finally:
        await dispose_engine()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        # psycopg async cannot run on the Windows default ProactorEventLoop.
        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    except KeyboardInterrupt:
        logger.info("Core Worker stopped")


if __name__ == "__main__":
    main()

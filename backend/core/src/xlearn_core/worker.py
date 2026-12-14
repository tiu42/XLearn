"""Core Worker entrypoint: ``python -m xlearn_core.worker`` (10.3).

Jobs (outbox relay, due reminders, attempt expiry…) are added under ``jobs/``
as their features are built.
"""

import asyncio
import logging

logger = logging.getLogger("xlearn_core.worker")


async def run() -> None:
    logger.info("Core Worker started (no jobs registered yet)")
    await asyncio.Event().wait()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        # psycopg async cannot run on the Windows default ProactorEventLoop.
        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    except KeyboardInterrupt:
        logger.info("Core Worker stopped")


if __name__ == "__main__":
    main()

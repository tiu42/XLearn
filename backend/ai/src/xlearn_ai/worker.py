"""Content Worker entrypoint: ``python -m xlearn_ai.worker`` (10.4).

Runs the media pipeline (UC-16 2a). Consumers (indexer, generation jobs…) are added under
``workers/`` as their features are built.
"""

import asyncio
import logging

from xlearn_ai.db.engine import get_engine
from xlearn_ai.workers import media_pipeline

logger = logging.getLogger("xlearn_ai.worker")


async def run() -> None:
    logger.info("Content Worker started")
    try:
        await media_pipeline.run(get_engine())
        await asyncio.Event().wait()  # nothing to do, but not a crash to restart from
    finally:
        await get_engine().dispose()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        # psycopg async cannot run on the Windows default ProactorEventLoop.
        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    except KeyboardInterrupt:
        logger.info("Content Worker stopped")


if __name__ == "__main__":
    main()

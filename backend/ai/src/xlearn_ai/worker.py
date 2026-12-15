"""Content Worker entrypoint: ``python -m xlearn_ai.worker`` (10.4).

Consumers (media pipeline, indexer, generation jobs…) are added under
``workers/`` as their features are built.
"""

import asyncio
import logging

logger = logging.getLogger("xlearn_ai.worker")


async def run() -> None:
    logger.info("Content Worker started (no consumers registered yet)")
    await asyncio.Event().wait()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        # psycopg async cannot run on the Windows default ProactorEventLoop.
        asyncio.run(run(), loop_factory=asyncio.SelectorEventLoop)
    except KeyboardInterrupt:
        logger.info("Content Worker stopped")


if __name__ == "__main__":
    main()

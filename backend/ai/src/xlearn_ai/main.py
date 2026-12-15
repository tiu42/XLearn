"""AI Service: FastAPI app on :8000 (10.4)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text

from xlearn_ai.db.engine import get_engine
from xlearn_ai.settings import get_settings
from xlearn_shared.problem import ProblemError, install_problem_handlers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await get_engine().dispose()


app = FastAPI(title="XLearn AI Service", lifespan=lifespan)
install_problem_handlers(app)


@app.get("/health", operation_id="getAiHealth", tags=["Health"])
async def get_health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/health/ready", operation_id="getAiReadiness", tags=["Health"])
async def get_readiness() -> dict[str, str]:
    """Readiness: PostgreSQL and Redis answer."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        redis = Redis.from_url(get_settings().redis_url)
        try:
            await redis.ping()
        finally:
            await redis.aclose()
    except Exception as exc:
        raise ProblemError(
            503, "DEPENDENCY_UNAVAILABLE", "Dịch vụ phụ thuộc chưa sẵn sàng"
        ) from exc
    return {"status": "ready"}

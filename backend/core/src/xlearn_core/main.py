"""Core API: FastAPI app on :8080. Module routers are mounted here (10.3)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from xlearn_core.common.db.session import dispose_engine, get_engine
from xlearn_core.common.redis import close_redis, get_redis
from xlearn_core.modules.auth.router import router as auth_router
from xlearn_core.modules.courses.authoring_router import router as authoring_router
from xlearn_core.modules.courses.outline_router import router as outline_router
from xlearn_core.modules.courses.router import router as courses_router
from xlearn_core.modules.exams.authoring_router import router as exam_authoring_router
from xlearn_core.modules.exams.router import router as exams_router
from xlearn_core.modules.home.router import router as home_router
from xlearn_core.modules.learning.learner_router import router as learner_router
from xlearn_core.modules.learning.router import router as learning_router
from xlearn_core.modules.lessons.router import router as lessons_router
from xlearn_core.modules.media.router import router as media_router
from xlearn_core.modules.notifications.router import router as notifications_router
from xlearn_core.modules.questions.router import router as questions_router
from xlearn_core.modules.quizzes.router import router as quizzes_router
from xlearn_core.modules.reports.router import router as reports_router
from xlearn_core.modules.users.router import router as users_router
from xlearn_shared.problem import ProblemError, install_problem_handlers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()
    await close_redis()


app = FastAPI(title="XLearn Core API", lifespan=lifespan)
install_problem_handlers(app)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(courses_router)
app.include_router(authoring_router)
app.include_router(outline_router)
app.include_router(lessons_router)
app.include_router(media_router)
app.include_router(learning_router)
app.include_router(learner_router)
app.include_router(questions_router)
app.include_router(quizzes_router)
app.include_router(exams_router)
app.include_router(exam_authoring_router)
app.include_router(notifications_router)
app.include_router(reports_router)
app.include_router(home_router)


@app.get("/health", operation_id="getHealth", tags=["Health"])
async def get_health() -> dict[str, str]:
    """Liveness: the process is up."""
    return {"status": "ok"}


@app.get("/health/ready", operation_id="getReadiness", tags=["Health"])
async def get_readiness() -> dict[str, str]:
    """Readiness: PostgreSQL and Redis answer."""
    try:
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        await get_redis().ping()
    except Exception as exc:
        raise ProblemError(
            503, "DEPENDENCY_UNAVAILABLE", "Dịch vụ phụ thuộc chưa sẵn sàng"
        ) from exc
    return {"status": "ready"}

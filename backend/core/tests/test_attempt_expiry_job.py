"""The Core Worker submits quiz and exam attempts whose time is up, without waiting for the
learner to come back (UC-08 3b, UC-11 4a)."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta

from course_world import World
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from test_exam_attempt_api import ExamWorld
from test_exam_attempt_api import direct_url as direct_url
from test_quiz_attempt_api import QuizWorld

from xlearn_core.jobs import attempt_expiry


def run_job() -> int:
    async def run() -> int:
        engine = create_async_engine(os.environ["XL_CORE_DB_URL"])
        try:
            sessions = async_sessionmaker(engine, expire_on_commit=False)
            return await attempt_expiry.run(sessions, None, datetime.now(UTC))
        finally:
            await engine.dispose()

    return asyncio.run(run())


def test_quiz_attempt_submitted_when_time_is_up(world: World) -> None:
    qw = QuizWorld(world, time_limit_minutes=10, pass_score=4)
    qw.standard()
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    assert run_job() == 0  # time is not up yet

    deadline = datetime.now(UTC) - timedelta(seconds=1)
    world.execute(
        "UPDATE learning.quiz_attempts SET deadline_at = :d WHERE id = :a",
        d=deadline,
        a=attempt["id"],
    )
    assert run_job() == 1
    assert run_job() == 0  # nothing left
    [row] = qw.intro()["attempts"]
    assert (row["status"], row["autoSubmitted"], row["score"]) == ("SUBMITTED", True, 4)
    assert datetime.fromisoformat(row["submittedAt"]) == deadline
    assert qw.progress() == ("COMPLETED", 4)


def test_exam_attempt_submitted_when_time_is_up_or_closed(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    ew.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    assert run_job() == 0

    ew.expire(attempt)
    assert run_job() == 1
    row = ew.row(attempt)
    assert (row["status"], row["auto_submitted"], row["score"]) == ("GRADED", True, 4)
    assert row["submitted_at"] == row["deadline_at"]


def test_closing_an_exam_ends_its_attempts(world: World) -> None:
    ew = ExamWorld(world)
    ew.standard()
    attempt = ew.start()
    world.execute(
        "UPDATE exam.exams SET close_at = now() - interval '1 second' WHERE id = :e", e=ew.id
    )
    assert run_job() == 1
    assert ew.row(attempt)["status"] == "GRADED"

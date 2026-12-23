"""UC-20 6b: regrading a question after its answer was changed."""

from __future__ import annotations

import json
import uuid
from typing import Any

from course_world import EMAIL, World
from test_course_management_api import sign_in, with_role
from test_course_outline_api import ok, refused, scalar
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows
from test_exam_grading_api import TEACHER, Grading


def questions(world: Grading) -> list[uuid.UUID]:
    return [
        r["question_id"]
        for r in rows(
            world.w,
            "SELECT question_id FROM exam.exam_questions WHERE exam_id = :e ORDER BY position",
            e=world.id,
        )
    ]


def new_version(world: World, question: uuid.UUID, **content: Any) -> None:
    """What editing the question in the bank does: a new version becomes the current one."""
    version = world.insert(
        "bank.question_versions",
        question_id=question,
        version_no=2,
        stem="Sửa lại",
        options=json.dumps(content["options"]) if "options" in content else None,
        accepted_answers=json.dumps(content["accepted"]) if "accepted" in content else None,
    )
    world.execute(
        "UPDATE bank.questions SET current_version_id = :v WHERE id = :q", v=version, q=question
    )


def regrade(world: Grading, question: uuid.UUID) -> Any:
    return world.w.client.post(f"/exams/{world.id}/questions/{question}/regrade")


def test_regrade_follows_the_new_answer(teach: World) -> None:
    world = Grading(teach)
    true_false, short = questions(world)
    attempt = world.take(choice="A")  # "Đúng": wrong for now
    ok(world.grade(attempt, 2, 6))  # the short answer, by hand
    assert ok(teach.client.get(f"/exams/{world.id}/regrade-candidates")) == []
    assert world.row(attempt)["score"] == 6

    new_version(
        teach,
        true_false,
        options=[{"id": "o0", "text": "Đúng", "is_correct": True}, {"id": "o1", "text": "Sai"}],
    )
    [candidate] = ok(teach.client.get(f"/exams/{world.id}/regrade-candidates"))
    assert candidate["questionId"] == str(true_false)
    assert (candidate["currentVersionNo"], candidate["attempts"], candidate["outdated"]) == (
        2,
        1,
        1,
    )

    assert ok(regrade(world, true_false)) == {"attempts": 1, "changed": 1}
    row = world.row(attempt)
    assert (row["status"], row["score"], row["passed"]) == ("GRADED", 10, True)
    assert ok(teach.client.get(f"/exams/{world.id}/regrade-candidates")) == []
    # Again: nothing moves, nothing changes.
    assert ok(regrade(world, true_false)) == {"attempts": 1, "changed": 0}
    # The manual score of the short answer stays, whatever its key says.
    new_version(teach, short, accepted=["Không có đáp án này"])
    ok(regrade(world, short))
    assert world.row(attempt)["score"] == 10
    [log] = rows(
        teach,
        "SELECT after FROM ops.audit_logs WHERE action = 'exam.regrade'"
        " AND after->>'questionId' = :q",
        q=str(true_false),
    )[:1]
    assert log["after"]["changes"][0]["after"]["score"] == 10


def test_a_waiting_answer_can_be_graded_by_a_new_key(teach: World) -> None:
    world = Grading(teach)
    _, short = questions(world)
    attempt = world.take(choice="B", text="Gọi cho trưởng phòng")
    assert world.row(attempt)["status"] == "PENDING_GRADING"
    new_version(teach, short, accepted=["Báo IT", "Gọi cho trưởng phòng"])
    teach.execute(
        "UPDATE exam.exams SET issues_certificate = true,"
        " results_published_at = now() - interval '1 minute' WHERE id = :e",
        e=world.id,
    )
    assert ok(regrade(world, short)) == {"attempts": 1, "changed": 1}
    row = world.row(attempt)
    assert (row["status"], row["score"], row["passed"]) == ("GRADED", 10, True)
    certificates = scalar(
        teach,
        "SELECT count(*) FROM learning.certificates WHERE exam_attempt_id = :a",
        a=attempt["id"],
    )
    assert certificates == 1


def test_who_may_regrade(teach: World) -> None:
    world = Grading(teach)
    true_false, _ = questions(world)
    world.take()
    refused(regrade(world, uuid.uuid4()), 404, "NOT_FOUND")
    sign_in(teach, EMAIL)
    refused(regrade(world, true_false), 403, "FORBIDDEN")
    other = teach.user("gv2@x.internal", "Giảng viên khác")
    with_role(teach, other, "INSTRUCTOR")
    sign_in(teach, "gv2@x.internal")
    refused(regrade(world, true_false), 404, "NOT_FOUND")
    assert teach.client.get(f"/exams/{world.id}/regrade-candidates").status_code == 404
    sign_in(teach, TEACHER)
    ok(regrade(world, true_false))

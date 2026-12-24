"""UC-20 step 6, grading and publishing results, and what they do to the course."""

from __future__ import annotations

from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import sign_in, teaches
from test_course_outline_api import ok, refused, republish, scalar
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows
from test_exam_attempt_api import ExamWorld, Q

TEACHER = "gv@x.internal"


class Grading(ExamWorld):
    """Two questions: true/false (4 points) and a short answer (6), pass mark 50 %."""

    def __init__(self, world: World, **values: Any) -> None:
        super().__init__(world, pass_score_pct=50, **values)
        teaches(world, self.course)
        self.fixed(
            self.question(
                "TRUE_FALSE", "Được chia sẻ mật khẩu?", options=[("Đúng", False), ("Sai", True)]
            ),
            4,
        )
        self.fixed(self.question("SHORT_TEXT", "Bạn làm gì khi gặp?", accepted=["Báo IT"]), 6)

    def take(self, choice: str = "B", text: str = "Gọi cho trưởng phòng") -> Q:
        """An attempt submitted by the learner; signed in as the instructor afterwards."""
        sign_in(self.w, EMAIL)
        attempt = self.start()
        self.save(attempt, 1, {"response": {"selectedKeys": [choice]}})
        if text:
            self.save(attempt, 2, {"response": {"textAnswer": text}})
        self.submit(attempt)
        sign_in(self.w, TEACHER)
        return attempt

    def grade(self, attempt: Q, position: int, score: float, reason: str | None = None) -> Any:
        return self.w.client.put(
            f"/exam-attempts/{attempt['id']}/answers/{position}/grade",
            json={"score": score, "reason": reason},
        )

    def publish_results(self) -> Any:
        return self.w.client.post(f"/exams/{self.id}/results/publish")

    def seen_by_learner(self) -> Any:
        sign_in(self.w, EMAIL)
        attempts = self.w.get(f"/exams/{self.id}")["myAttempts"]
        sign_in(self.w, TEACHER)
        return attempts


def test_lists_attempts_and_reads_one(teach: World) -> None:
    """Answers, right answers and scores, for the instructor only."""
    world = Grading(teach)
    absent = teach.user("vang@x.internal", "Người Vắng")
    teach.insert("exam.exam_assignees", exam_id=world.id, user_id=absent)
    attempt = world.take()
    page = teach.get(f"/exams/{world.id}/attempts")
    assert [(i["user"]["fullName"], i["state"]) for i in page["items"]] == [
        ("Nguyễn Minh Anh", "PENDING_GRADING"),
        ("Người Vắng", "NOT_STARTED"),
    ]
    assert page["items"][0]["attempts"][0]["id"] == attempt["id"]
    assert page["counts"] == {
        "all": 2,
        "pendingGrading": 1,
        "inProgress": 0,
        "graded": 0,
        "notStarted": 1,
    }
    assert (page["stats"]["submittedCount"], page["stats"]["pendingAnswerCount"]) == (1, 1)
    assert page["firstPendingAttemptId"] == attempt["id"]
    only = teach.get(f"/exams/{world.id}/attempts", state="NOT_STARTED", q="vang")
    assert (only["totalCount"], only["items"][0]["attempts"]) == (1, [])
    first = teach.get(f"/exams/{world.id}/attempts", limit=1)
    rest = teach.get(f"/exams/{world.id}/attempts", limit=1, cursor=first["page"]["nextCursor"])
    assert rest["items"][0]["user"]["fullName"] == "Người Vắng"

    path = f"/authoring/exam-attempts/{attempt['id']}"
    view = teach.get(path)
    choice, short = view["questions"]
    assert (choice["correctKeys"], choice["score"], choice["isCorrect"]) == (["B"], 4, True)
    assert short["response"]["textAnswer"] == "Gọi cho trưởng phòng"
    assert (short["acceptedAnswers"], short["waiting"], short["score"]) == (["Báo IT"], True, None)
    assert (view["waitingCount"], view["attempt"]["score"]) == (1, None)

    sign_in(teach, EMAIL)
    for hidden in (path, f"/exams/{world.id}/attempts"):
        refused(teach.client.get(hidden), 403, "FORBIDDEN")
    refused(world.grade(attempt, 2, 6), 403, "FORBIDDEN")
    # An instructor who does not manage the exam.
    teach.execute("DELETE FROM content.course_instructors")
    sign_in(teach, TEACHER)
    refused(teach.client.get(path), 404, "NOT_FOUND")
    refused(world.grade(attempt, 2, 6), 404, "NOT_FOUND")


def test_lists_a_row_per_attempt(teach: World) -> None:
    world = Grading(teach, max_attempts=3)
    absent = teach.user("vang@x.internal", "Người Vắng")
    teach.insert("exam.exam_assignees", exam_id=world.id, user_id=absent)
    first = world.take()
    assert ok(world.grade(first, 2, 6))["attempt"]["status"] == "GRADED"
    second = world.take()
    third = world.take(text="")

    path = f"/exams/{world.id}/attempts"
    page = teach.get(path, perAttempt=True)
    # Waiting for a grade, then the latest to start; not who has not started.
    assert [(i["attempt"] and i["attempt"]["id"], i["state"]) for i in page["items"]] == [
        (second["id"], "PENDING_GRADING"),
        (third["id"], "GRADED"),
        (first["id"], "GRADED"),
    ]
    assert len(page["items"][0]["attempts"]) == 3
    assert page["totalCount"] == 3
    assert (page["counts"]["pendingGrading"], page["counts"]["graded"]) == (1, 2)

    graded = teach.get(path, perAttempt=True, state="GRADED")
    assert [i["attempt"]["id"] for i in graded["items"]] == [third["id"], first["id"]]
    seen, cursor = [], {}
    for _ in range(3):
        one = teach.get(path, perAttempt=True, limit=1, **cursor)
        seen += one["items"]
        cursor = {"cursor": one["page"]["nextCursor"]}
    assert (seen, one["page"]["hasMore"]) == (page["items"], False)

    # A row per candidate otherwise.
    people = teach.get(path)
    assert [i["attempt"] for i in people["items"]] == [None, None]


def test_an_attempt_in_progress_is_not_shown(teach: World) -> None:
    world = Grading(teach)
    sign_in(teach, EMAIL)
    attempt = world.start()
    sign_in(teach, TEACHER)
    path = f"/authoring/exam-attempts/{attempt['id']}"
    refused(teach.client.get(path), 409, "ATTEMPT_IN_PROGRESS")
    refused(world.grade(attempt, 1, 1), 409, "ATTEMPT_IN_PROGRESS")
    world.expire(attempt)  # time is up: submitted as soon as someone looks
    assert teach.get(path)["attempt"]["autoSubmitted"] is True


def test_grades_a_short_answer_by_hand(teach: World) -> None:
    """The last one waiting makes the attempt GRADED with score and passed."""
    world = Grading(teach)
    world.fixed(world.question("SHORT_TEXT", "Vì sao?", accepted=["An toàn"]), 2)
    sign_in(teach, EMAIL)
    attempt = world.start()
    world.save(attempt, 1, {"response": {"selectedKeys": ["A"]}})  # wrong
    world.save(attempt, 2, {"response": {"textAnswer": "Hỏi đồng nghiệp"}})
    world.save(attempt, 3, {"response": {"textAnswer": "Để khỏi lộ"}})
    world.submit(attempt)
    sign_in(teach, TEACHER)

    view = ok(world.grade(attempt, 2, 4.5))  # no reason needed the first time
    assert (view["attempt"]["status"], view["waitingCount"]) == ("PENDING_GRADING", 1)
    assert view["questions"][1]["gradedBy"] == "Trần Giảng Viên"
    over = refused(world.grade(attempt, 3, 2.5), 400, "VALIDATION_FAILED")
    assert over["errors"][0]["code"] == "OVER_POINTS"
    view = ok(world.grade(attempt, 3, 2))
    done = view["attempt"]
    assert (done["status"], done["score"], done["maxScore"]) == ("GRADED", 6.5, 12)
    assert (done["passed"], view["nextPendingAttemptId"]) == (True, None)
    assert [q["isCorrect"] for q in view["questions"]] == [False, False, True]


def test_changing_a_score_needs_a_reason(teach: World) -> None:
    """Within the points of the question; in the audit log."""
    world = Grading(teach)
    attempt = world.take(text="Báo IT")
    assert world.row(attempt)["score"] == 10
    missing = refused(world.grade(attempt, 1, 0), 400, "VALIDATION_FAILED")
    assert missing["errors"][0] == {"field": "reason", "code": "REQUIRED"}
    refused(world.grade(attempt, 1, 5, "Cộng thêm"), 400, "VALIDATION_FAILED")
    ok(world.grade(attempt, 1, 4))  # the same score changes nothing
    assert scalar(teach, "SELECT count(*) FROM ops.audit_logs") == 0

    view = ok(world.grade(attempt, 2, 0.5, "Chép lại từ tài liệu"))
    assert (view["attempt"]["score"], view["attempt"]["passed"]) == (4.5, False)
    short = view["questions"][1]
    assert (short["score"], short["autoScore"], short["gradeReason"]) == (
        0.5,
        6,
        "Chép lại từ tài liệu",
    )
    (log,) = rows(teach, "SELECT action, actor_user_id, before, after FROM ops.audit_logs")
    assert (log.action, log.actor_user_id) == ("exam.grade", teach.instructor)
    assert log.before == {"position": 2, "score": 6}
    assert log.after == {"position": 2, "score": 0.5, "reason": "Chép lại từ tài liệu"}


def test_results_wait_for_every_grade(teach: World) -> None:
    """409 PENDING_GRADING."""
    world = Grading(teach)
    attempt = world.take()
    body = refused(world.publish_results(), 409, "PENDING_GRADING")
    assert body["pendingAnswerCount"] == 1
    assert world.seen_by_learner()[0]["score"] is None
    ok(world.grade(attempt, 2, 3))
    assert world.seen_by_learner()[0]["score"] is None  # graded, not published
    assert ok(world.publish_results())["resultsPublishedAt"] is not None
    assert world.seen_by_learner()[0]["score"] == 7


def test_publishing_results_shows_scores_and_issues_certificates(teach: World) -> None:
    """One per passed candidate; publishing twice issues no second one."""
    world = Grading(teach, issues_certificate=True, max_attempts=3)
    world.take(text="Báo IT")
    world.take(text="Báo IT")
    failed = world.take(choice="A", text="")
    count = "SELECT count(*) FROM learning.certificates"
    assert scalar(teach, count) == 0
    ok(world.publish_results())
    assert [a["passed"] for a in world.seen_by_learner()] == [True, True, False]
    assert scalar(teach, count) == 1
    ok(world.publish_results())
    assert scalar(teach, count) == 1
    published = "SELECT count(*) FROM ops.audit_logs WHERE action = 'exam.publish_results'"
    assert scalar(teach, published) == 1

    # Graded up once the results are out: the certificate comes with the new score.
    teach.execute("DELETE FROM learning.certificates")
    ok(world.grade(failed, 1, 4, "Đề sai"))
    assert scalar(teach, count) == 0  # 4 of 10
    ok(world.grade(failed, 2, 1, "Đề sai"))
    assert scalar(teach, count) == 1


def test_results_can_be_published_on_submit(teach: World) -> None:
    """The immediate mode."""
    world = Grading(teach, issues_certificate=True, max_attempts=3)
    first = world.take(text="Báo IT")
    assert world.seen_by_learner()[0]["score"] is None

    def switch(on: bool) -> Any:
        tag = teach.client.get(f"/authoring/exams/{world.id}").headers["ETag"]
        return teach.client.patch(
            f"/exams/{world.id}", json={"publishOnSubmit": on}, headers={"If-Match": tag}
        )

    # Allowed after an attempt, and it publishes what is already graded.
    assert ok(switch(True))["resultsPublishedAt"] is not None
    assert world.seen_by_learner()[0]["passed"] is True
    assert (
        scalar(teach, "SELECT exam_attempt_id FROM learning.certificates") == world.row(first)["id"]
    )
    waiting = world.take()
    world.take(choice="A", text="")
    assert [a["score"] for a in world.seen_by_learner()] == [10, None, 0]
    ok(world.grade(waiting, 2, 2))
    assert world.seen_by_learner()[1]["score"] == 6
    refused(switch(False), 409, "RESULTS_PUBLISHED")


def test_a_new_exam_can_publish_on_submit(teach: World) -> None:
    world = Grading(teach, status="DRAFT", publish_on_submit=True)
    published = ok(teach.client.post(f"/exams/{world.id}/publish"))
    assert published["resultsPublishedAt"] == published["publishedAt"]


@pytest.mark.parametrize("rule", ["PASS_EXAM", "ALL_LESSONS_AND_EXAM"])
def test_a_final_exam_completes_the_course(teach: World, rule: str) -> None:
    """The exam rule alone, and together with all lessons."""
    world = Grading(teach, max_attempts=3)
    (lesson,) = teach.lessons(world.course, "PUBLISHED")
    teach.execute(
        "UPDATE content.courses SET completion_rule = CAST(:r AS content.completion_rule),"
        " final_exam_id = :e, issues_certificate = true WHERE id = :c",
        r=rule,
        e=world.id,
        c=world.course,
    )
    enrollment = teach.enroll(world.course)

    def status() -> str:
        found: str = scalar(
            teach, "SELECT status::text FROM learning.enrollments WHERE id = :e", e=enrollment
        )
        return found

    def finish_lesson() -> None:
        sign_in(teach, EMAIL)
        events = [
            {
                "clientEventId": f"00000000-0000-4000-8000-00000000000{i}",
                "lessonId": str(lesson),
                "type": t,
            }
            for i, t in enumerate(("LESSON_OPEN", "TEXT_SCROLL_END"))
        ]
        ok(teach.client.post("/learning-events", json={"events": events}))
        sign_in(teach, TEACHER)

    world.take(choice="A", text="")  # failed
    world.take(text="Báo IT")
    assert status() == "ACTIVE"  # not known before the results are published
    ok(world.publish_results())
    if rule == "ALL_LESSONS_AND_EXAM":
        assert status() == "ACTIVE"
        finish_lesson()
    assert status() == "COMPLETED"
    assert scalar(teach, "SELECT count(*) FROM learning.certificates WHERE course_id IS NOT NULL")


def test_lessons_alone_do_not_finish_a_course_with_an_exam(teach: World) -> None:
    """Whichever comes last completes it: here the exam, once graded."""
    world = Grading(teach, publish_on_submit=True, max_attempts=2)
    world.publish()
    (lesson,) = teach.lessons(world.course, "PUBLISHED")
    enrollment = teach.enroll(world.course)
    teach.execute(
        "INSERT INTO learning.lesson_progress (user_id, lesson_id, enrollment_id, status,"
        " completed_at) VALUES (:u, :l, :e, 'COMPLETED', now())",
        u=teach.learner,
        l=lesson,
        e=enrollment,
    )
    status = "SELECT status::text FROM learning.enrollments"
    tag = teach.client.get(f"/authoring/courses/{world.course}").headers["ETag"]
    ok(
        teach.client.patch(
            f"/courses/{world.course}",
            json={"completionRule": "ALL_LESSONS_AND_EXAM", "finalExamId": str(world.id)},
            headers={"If-Match": tag},
        )
    )
    republish(teach, world.course)
    assert scalar(teach, status) == "ACTIVE"
    attempt = world.take()
    assert scalar(teach, status) == "ACTIVE"
    ok(world.grade(attempt, 2, 6))
    assert scalar(teach, status) == "COMPLETED"


def test_changing_the_rule_counts_what_was_done(teach: World) -> None:
    """A learner who already meets the new rule finishes when it is published."""
    world = Grading(teach)
    teach.lessons(world.course, "PUBLISHED")
    teach.enroll(world.course)
    world.take(text="Báo IT")
    ok(world.publish_results())
    status = "SELECT status::text FROM learning.enrollments"
    assert scalar(teach, status) == "ACTIVE"
    tag = teach.client.get(f"/authoring/courses/{world.course}").headers["ETag"]
    ok(
        teach.client.patch(
            f"/courses/{world.course}",
            json={"completionRule": "PASS_EXAM", "finalExamId": str(world.id)},
            headers={"If-Match": tag},
        )
    )
    assert scalar(teach, status) == "ACTIVE"
    republish(teach, world.course)
    assert scalar(teach, status) == "COMPLETED"

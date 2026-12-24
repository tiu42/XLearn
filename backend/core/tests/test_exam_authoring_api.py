"""UC-20 steps 1 to 5, setting up an exam."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from course_world import EMAIL, World
from test_course_management_api import image, sign_in, teaches, with_role
from test_course_management_api import uploads as uploads
from test_course_outline_api import ok, refused, republish, scalar
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows
from test_exam_attempt_api import ExamWorld
from test_exam_list_api import exam

TEACHER = "gv@x.internal"
SETTINGS = {"title": "Thi cuối khóa", "durationMinutes": 45, "passScorePct": 70}


def create(world: World, **values: Any) -> Any:
    return ok(world.client.post("/exams", json={**SETTINGS, **values}), 201)


def read(world: World, exam_id: Any) -> Any:
    return world.get(f"/authoring/exams/{exam_id}")


def tag(world: World, exam_id: Any) -> dict[str, str]:
    return {"If-Match": world.client.get(f"/authoring/exams/{exam_id}").headers["ETag"]}


def edit(world: World, exam_id: Any, **values: Any) -> Any:
    return world.client.patch(f"/exams/{exam_id}", json=values, headers=tag(world, exam_id))


def act(world: World, exam_id: Any, action: str) -> Any:
    return world.client.post(f"/exams/{exam_id}/{action}")


def set_paper(world: World, exam_id: Any, fixed: Any = (), rules: Any = ()) -> Any:
    return world.client.put(
        f"/exams/{exam_id}/questions",
        json={"fixed": list(fixed), "rules": list(rules)},
        headers=tag(world, exam_id),
    )


def assign(world: World, exam_id: Any, **targets: Any) -> Any:
    body = {name: [str(i) for i in ids] for name, ids in targets.items()}
    return world.client.put(f"/exams/{exam_id}/assignees", json=body, headers=tag(world, exam_id))


def codes(problem: Any) -> set[tuple[str, str]]:
    return {(e["field"], e["code"]) for e in problem["errors"]}


def iso(**delta: float) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


class Bank(ExamWorld):
    """The questions of ExamWorld and a draft exam of their course made through the API."""

    def __init__(self, world: World, **settings: Any) -> None:
        super().__init__(world)
        teaches(world, self.course)
        self.draft = create(world, courseId=str(self.course), **settings)["id"]

    def pick(self, qtype: str = "TRUE_FALSE", **values: Any) -> uuid.UUID:
        values.setdefault("options", [("Đúng", True), ("Sai", False)])
        return self.question(qtype, "Câu hỏi", **values)

    def ready(self) -> str:
        """Published, open, one question, given to the learner."""
        ok(set_paper(self.w, self.draft, [{"questionId": str(self.pick()), "points": 2}]))
        ok(assign(self.w, self.draft, userIds=[self.w.learner]))
        ok(act(self.w, self.draft, "publish"))
        ok(act(self.w, self.draft, "open"))
        id_: str = self.draft
        return id_


def test_creates_and_edits_a_draft(teach: World) -> None:
    """With or without a course; a stale If-Match answers 412."""
    alone = create(teach)
    assert (alone["course"], alone["state"], alone["maxAttempts"]) == (None, "DRAFT", 1)
    assert (alone["reviewMode"], alone["publishOnSubmit"], alone["sebConfig"]) == (
        "NEVER",
        False,
        None,
    )
    course = teach.course("An toàn thông tin")
    refused(
        teach.client.post("/exams", json={**SETTINGS, "courseId": str(course)}), 404, "NOT_FOUND"
    )
    teaches(teach, course)
    made = create(teach, courseId=str(course), openAt=iso(days=1), closeAt=iso(days=2))
    assert made["course"]["title"] == "An toàn thông tin"

    stale = tag(teach, made["id"])
    after = ok(
        edit(
            teach,
            made["id"],
            title="  Sát hạch  ",
            description="",
            maxAttempts=2,
            issuesCertificate=True,
            certificateValidityMonths=12,
        )
    )
    assert (after["title"], after["description"], after["maxAttempts"]) == ("Sát hạch", None, 2)
    assert (after["certificateValidityMonths"], after["durationMinutes"]) == (12, 45)
    refused(
        teach.client.patch(f"/exams/{made['id']}", json={"title": "Khác"}, headers=stale),
        412,
        "PRECONDITION_FAILED",
    )
    wrong = refused(edit(teach, made["id"], closeAt=iso(hours=1)), 400, "VALIDATION_FAILED")
    assert codes(wrong) == {("closeAt", "CLOSE_BEFORE_OPEN")}
    for bad in ({"durationMinutes": 0}, {"title": None}, {"passScorePct": 101}, {"status": "X"}):
        assert edit(teach, made["id"], **bad).status_code in (400, 422)
    assert read(teach, made["id"])["title"] == "Sát hạch"


def test_lists_only_the_exams_one_manages(teach: World) -> None:
    """An admin sees all; anyone else's answers 404."""
    mine, other = teach.course("Của tôi"), teach.course("Của người khác")
    teaches(teach, mine)
    colleague = teach.user("khac@x.internal", "Giảng Viên Khác")
    exam(teach, "Đang mở", course_id=mine)
    exam(teach, "Đã đóng", -5, -2, course_id=mine)
    theirs = exam(teach, "Của khóa khác", course_id=other)
    theirs_alone = exam(teach, "Đề riêng của họ", created_by=colleague)
    create(teach)
    page = teach.get("/authoring/exams")
    assert [e["title"] for e in page["items"]] == ["Thi cuối khóa", "Đã đóng", "Đang mở"]
    assert page["counts"] == {
        "all": 3,
        "draft": 1,
        "upcoming": 0,
        "ongoing": 1,
        "ended": 1,
        "archived": 0,
    }
    assert page["items"][2]["candidateCount"] == 1
    assert page["stats"]["ongoingCount"] == 1

    def titles(**params: Any) -> list[str]:
        return [e["title"] for e in teach.get("/authoring/exams", **params)["items"]]

    assert titles(state="ENDED") == ["Đã đóng"]
    assert titles(q="dang mo") == ["Đang mở"]
    assert titles(courseId=mine) == ["Đã đóng", "Đang mở"]
    first = teach.get("/authoring/exams", limit=2)
    assert titles(limit=2, cursor=first["page"]["nextCursor"]) == ["Đang mở"]

    for hidden in (theirs, theirs_alone):
        refused(teach.client.get(f"/authoring/exams/{hidden}"), 404, "NOT_FOUND")
        refused(
            teach.client.patch(f"/exams/{hidden}", json={}, headers={"If-Match": "x"}),
            404,
            "NOT_FOUND",
        )
        refused(act(teach, hidden, "close"), 404, "NOT_FOUND")
        refused(teach.client.get(f"/exams/{hidden}/attempts"), 404, "NOT_FOUND")

    sign_in(teach, EMAIL)
    refused(teach.client.get("/authoring/exams"), 403, "FORBIDDEN")
    refused(teach.client.post("/exams", json=SETTINGS), 403, "FORBIDDEN")

    with_role(teach, teach.instructor, "ADMIN")
    sign_in(teach, TEACHER)
    assert teach.get("/authoring/exams")["totalCount"] == 5
    assert read(teach, theirs_alone)["title"] == "Đề riêng của họ"


def test_learners_never_see_a_draft(teach: World) -> None:
    """Neither in the list nor by its id."""
    draft = create(teach, openAt=iso(days=-1))["id"]
    ok(assign(teach, draft, userIds=[teach.learner]))
    sign_in(teach, EMAIL)
    assert teach.get("/me/exams")["items"] == []
    refused(teach.client.get(f"/exams/{draft}"), 404, "NOT_FOUND")
    refused(teach.client.post(f"/exams/{draft}/attempts"), 404, "NOT_FOUND")


def test_sets_fixed_questions_and_rules(teach: World) -> None:
    """Only APPROVED questions of usage EXAM or BOTH; tells how many are available."""
    bank = Bank(teach)
    good = bank.pick(topic=True, difficulty="EASY")
    both = bank.pick(topic=True, difficulty="EASY", usage="BOTH")
    bank.pick(topic=True, difficulty="HARD")
    practice = bank.pick(topic=True, usage="PRACTICE")
    draft = bank.pick(topic=True, status="DRAFT")
    elsewhere = teach.course("Khóa khác")
    foreign = bank.pick()
    teach.execute("UPDATE bank.questions SET course_id = :c WHERE id = :q", c=elsewhere, q=foreign)

    # Only the topics of the course's bank.
    sources = teach.get(f"/exams/{bank.draft}/question-sources")["items"]
    assert [s["id"] for s in sources] == [str(bank.topic)]
    topic = sources[0]
    assert (topic["easy"], topic["medium"], topic["hard"]) == (2, 0, 1)

    body = refused(
        set_paper(
            teach,
            bank.draft,
            [{"questionId": str(q), "points": 1} for q in (good, practice, draft, foreign)],
            [{"topicId": str(uuid.uuid4()), "questionCount": 1, "pointsEach": 1}],
        ),
        422,
        "QUESTION_NOT_USABLE",
    )
    assert codes(body) == {
        ("fixed.1.questionId", "QUESTION_NOT_USABLE"),
        ("fixed.2.questionId", "QUESTION_NOT_USABLE"),
        ("fixed.3.questionId", "QUESTION_NOT_USABLE"),
        ("rules.0.topicId", "NOT_FOUND"),
    }

    def rule(count: int, difficulty: str | None = None) -> dict[str, Any]:
        return {
            "topicId": str(bank.topic),
            "difficulty": difficulty,
            "questionCount": count,
            "pointsEach": 0.5,
        }

    # A draft may be short of questions. The fixed one is not drawn again, and the second rule
    # cannot count on the question the first one may take.
    after = ok(
        set_paper(
            teach,
            bank.draft,
            [{"questionId": str(good), "points": 1.25}],
            [rule(1, "EASY"), rule(2)],
        )
    )
    assert [(r["available"], r["missing"]) for r in after["rules"]] == [(1, 0), (1, 1)]
    assert (after["questionCount"], after["totalPoints"]) == (4, 2.75)
    assert {"code": "NOT_ENOUGH_QUESTIONS", "field": "rules.1"} in after["issues"]

    # Replaces everything; a question no longer usable may stay, but the exam says so.
    teach.execute("UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=good)
    after = ok(
        set_paper(teach, bank.draft, [{"questionId": str(q), "points": 1} for q in (both, good)])
    )
    assert [(q["questionId"], q["usable"]) for q in after["fixed"]] == [
        (str(both), True),
        (str(good), False),
    ]
    assert after["rules"] == []
    twice = [{"questionId": str(both), "points": 1}] * 2
    assert set_paper(teach, bank.draft, twice).status_code == 400

    # A standalone exam takes questions from its own bank only.
    alone = create(teach)["id"]
    refused(
        set_paper(teach, alone, [{"questionId": str(both), "points": 1}]),
        422,
        "QUESTION_NOT_USABLE",
    )
    assert teach.get(f"/exams/{alone}/question-sources")["items"] == []
    own = ok(
        teach.client.post(
            f"/exams/{alone}/bank/questions",
            json={
                "type": "TRUE_FALSE",
                "usage": "PRACTICE",
                "difficulty": "EASY",
                "topicIds": [],
                "content": {
                    "stem": "Đúng không?",
                    "options": [
                        {"id": "a", "text": "Đúng", "isCorrect": True},
                        {"id": "b", "text": "Sai", "isCorrect": False},
                    ],
                    "acceptedAnswers": [],
                    "explanation": None,
                },
                "approve": True,
            },
        ),
        201,
    )
    assert ok(set_paper(teach, alone, [{"questionId": own["id"], "points": 1}]))["fixed"][0][
        "usable"
    ]


def test_candidates_are_the_union_of_the_targets(teach: World) -> None:
    """Courses, departments with those below, people; nobody counted twice."""
    course = teach.course("An toàn thông tin")
    teaches(teach, course)
    active = teach.user("a@x.internal", "An", department_id=teach.it)
    removed = teach.user("b@x.internal", "Bình", department_id=teach.it)
    teach.user("c@x.internal", "Chi", department_id=teach.sales)
    teach.user("d@x.internal", "Dũng", department_id=teach.sales, status="DISABLED")
    teach.enroll(course)  # the learner, also in a department below sales
    teach.enroll(course, user_id=active)
    teach.enroll(course, user_id=removed, status="REMOVED", removed_at=datetime.now(UTC))
    id_ = create(teach, courseId=str(course))["id"]
    after = ok(
        assign(
            teach,
            id_,
            courseIds=[course],
            departmentIds=[teach.sales],
            userIds=[teach.learner, active],
        )
    )
    assert after["targets"]["courses"][0]["candidateCount"] == 2
    assert after["targets"]["departments"][0]["candidateCount"] == 2  # with Hà Nội below
    assert {p["fullName"] for p in after["targets"]["people"]} == {"Nguyễn Minh Anh", "An"}
    assert after["candidateCount"] == 3
    listed = teach.get(f"/exams/{id_}/attempts")
    assert {i["user"]["fullName"] for i in listed["items"]} == {"Nguyễn Minh Anh", "An", "Chi"}

    # The whole list each time; only courses one manages, and people who can sign in.
    assert ok(assign(teach, id_, userIds=[active]))["candidateCount"] == 1
    other = teach.course("Khóa khác")
    for targets in (
        {"courseIds": [other]},
        {"departmentIds": [uuid.uuid4()]},
        {"userIds": [uuid.uuid4()]},
    ):
        refused(assign(teach, id_, **targets), 400, "VALIDATION_FAILED")
    found = teach.get("/exam-candidates/search", q="minh anh")["items"]
    assert [p["email"] for p in found] == [EMAIL]


def test_publishing_checks_the_exam(teach: World) -> None:
    """Enough questions, candidates, valid times: 422 with the reasons."""
    bank = Bank(teach, closeAt=iso(hours=-1))
    body = refused(act(teach, bank.draft, "publish"), 422, "EXAM_NOT_READY")
    assert codes(body) == {
        ("fixed", "NO_QUESTIONS"),
        ("assignees", "NO_CANDIDATES"),
        ("closeAt", "CLOSE_IN_PAST"),
    }
    bank.pick(topic=True)
    short = {"topicId": str(bank.topic), "questionCount": 2, "pointsEach": 1}
    ok(set_paper(teach, bank.draft, rules=[short]))
    ok(assign(teach, bank.draft, departmentIds=[teach.sales]))
    ok(edit(teach, bank.draft, closeAt=iso(days=2)))
    body = refused(act(teach, bank.draft, "publish"), 422, "EXAM_NOT_READY")
    assert codes(body) == {("rules.0", "NOT_ENOUGH_QUESTIONS")}
    ok(set_paper(teach, bank.draft, rules=[{**short, "questionCount": 1}]))
    published = ok(act(teach, bank.draft, "publish"))
    assert (published["state"], published["issues"]) == ("UPCOMING", [])
    refused(act(teach, bank.draft, "publish"), 409, "EXAM_NOT_DRAFT")

    # Once learners see it, it must stay fit to be taken.
    refused(set_paper(teach, bank.draft, rules=[short]), 422, "EXAM_NOT_READY")
    refused(assign(teach, bank.draft), 422, "EXAM_NOT_READY")
    assert read(teach, bank.draft)["candidateCount"] == 1
    sign_in(teach, EMAIL)
    assert "Thi cuối khóa" in [e["title"] for e in teach.get("/me/exams")["items"]]


def test_opening_and_closing_by_hand(teach: World) -> None:
    """now() into open_at and close_at; closing cuts the attempts in progress."""
    bank = Bank(teach, openAt=iso(days=3), closeAt=iso(days=4))
    refused(act(teach, bank.draft, "open"), 409, "EXAM_NOT_PUBLISHED")
    ok(set_paper(teach, bank.draft, [{"questionId": str(bank.pick()), "points": 2}]))
    ok(assign(teach, bank.draft, userIds=[teach.learner]))
    ok(act(teach, bank.draft, "publish"))
    refused(act(teach, bank.draft, "close"), 409, "EXAM_NOT_OPEN")
    opened = ok(act(teach, bank.draft, "open"))
    assert opened["state"] == "ONGOING"
    assert abs(datetime.fromisoformat(opened["openAt"]) - datetime.now(UTC)) < timedelta(minutes=1)
    refused(act(teach, bank.draft, "open"), 409, "EXAM_ALREADY_OPEN")

    bank.id = bank.draft
    sign_in(teach, EMAIL)
    attempt = bank.start()
    bank.save(attempt, 1, {"response": {"selectedKeys": ["A"]}})
    sign_in(teach, TEACHER)
    closed = ok(act(teach, bank.draft, "close"))
    assert closed["state"] == "ENDED"
    row = bank.row(attempt)
    assert (row["status"], row["auto_submitted"], row["score"]) == ("GRADED", True, 2)
    assert row["submitted_at"] == datetime.fromisoformat(closed["closeAt"])

    # Opened again, it stays open; what closing ended stays submitted.
    again = ok(act(teach, bank.draft, "open"))
    assert (again["state"], again["closeAt"]) == ("ONGOING", None)
    assert bank.row(attempt)["status"] == "GRADED"
    actions = rows(teach, "SELECT action FROM ops.audit_logs ORDER BY id")
    assert [a["action"] for a in actions] == [
        "exam.publish",
        "exam.open",
        "exam.close",
        "exam.open",
    ]


def test_an_exam_with_attempts_is_mostly_locked(teach: World) -> None:
    """409 for all but the times and the review settings."""
    bank = Bank(teach)
    bank.id = bank.ready()
    sign_in(teach, EMAIL)
    attempt = bank.start()
    sign_in(teach, TEACHER)
    for change in ({"title": "Tên khác"}, {"durationMinutes": 5}, {"requireSeb": True}):
        refused(edit(teach, bank.id, **change), 409, "EXAM_HAS_ATTEMPTS")
    refused(set_paper(teach, bank.id), 409, "EXAM_HAS_ATTEMPTS")
    refused(assign(teach, bank.id, userIds=[]), 409, "EXAM_HAS_ATTEMPTS")
    refused(act(teach, bank.id, "seb-config"), 409, "EXAM_HAS_ATTEMPTS")

    # The whole form may be sent again as long as nothing else changes.
    after = ok(
        edit(
            teach,
            bank.id,
            **SETTINGS,
            closeAt=iso(minutes=20),
            reviewMode="AFTER_CLOSE",
            reviewShowAnswer=False,
        )
    )
    assert (after["reviewMode"], after["reviewShowAnswer"]) == ("AFTER_CLOSE", False)
    assert bank.row(attempt)["status"] == "IN_PROGRESS"
    # A closing time already past ends the attempts, and moving it later revives none.
    teach.execute("UPDATE exam.exams SET open_at = now() - interval '2 hours'")
    ok(edit(teach, bank.id, closeAt=iso(minutes=-1)))
    ok(edit(teach, bank.id, closeAt=iso(hours=1)))
    assert bank.row(attempt)["status"] == "GRADED"


def test_deleting_a_draft_and_archiving(teach: World) -> None:
    """A course's final exam and an exam with attempts cannot be deleted."""
    bank = Bank(teach)
    gone = create(teach, courseId=str(bank.course))["id"]
    ok(set_paper(teach, gone, [{"questionId": str(bank.pick()), "points": 1}]))
    ok(assign(teach, gone, userIds=[teach.learner]))
    assert read(teach, gone)["canDelete"] is True
    assert teach.client.delete(f"/exams/{gone}").status_code == 204
    refused(teach.client.get(f"/authoring/exams/{gone}"), 404, "NOT_FOUND")

    teach.execute(
        "UPDATE content.courses SET final_exam_id = :e, completion_rule = 'PASS_EXAM'"
        " WHERE id = :c",
        e=bank.draft,
        c=bank.course,
    )
    final = read(teach, bank.draft)
    assert (final["isFinalExam"], final["canDelete"]) == (True, False)
    refused(teach.client.delete(f"/exams/{bank.draft}"), 409, "EXAM_IN_USE")

    bank.id = bank.ready()
    sign_in(teach, EMAIL)
    attempt = bank.start()
    bank.submit(attempt)
    sign_in(teach, TEACHER)
    refused(teach.client.delete(f"/exams/{bank.id}"), 409, "EXAM_IN_USE")
    refused(act(teach, bank.id, "archive"), 409, "EXAM_ALREADY_OPEN")
    ok(act(teach, bank.id, "close"))
    refused(act(teach, bank.id, "archive"), 409, "EXAM_IN_USE")  # still the final exam
    teach.execute(
        "UPDATE content.courses SET final_exam_id = NULL, completion_rule = 'ALL_LESSONS'"
    )
    assert ok(act(teach, bank.id, "archive"))["state"] == "ARCHIVED"
    refused(edit(teach, bank.id, title="Khác hẳn"), 409, "EXAM_ARCHIVED")

    # Whoever took it keeps their result; it is over for them and gone for the others.
    sign_in(teach, EMAIL)
    seen = teach.get(f"/exams/{bank.id}")
    assert (seen["state"], len(seen["myAttempts"])) == ("ENDED", 1)
    refused(teach.client.post(f"/exams/{bank.id}/attempts"), 422, "EXAM_NOT_OPEN")
    sign_in(teach, TEACHER)
    assert ok(act(teach, bank.id, "unarchive"))["state"] == "ENDED"


def test_extra_attempts_and_minutes(teach: World) -> None:
    """For one candidate, with a reason, in the audit log."""
    bank = Bank(teach)
    bank.id = bank.ready()

    def grant(user: Any, **values: Any) -> Any:
        return teach.client.put(f"/exams/{bank.id}/overrides", json={"userId": str(user), **values})

    sign_in(teach, EMAIL)
    attempt = bank.start()
    sign_in(teach, TEACHER)
    before = bank.row(attempt)["deadline_at"]
    assert grant(teach.learner, extraAttempts=1).status_code == 400  # no reason
    assert grant(teach.learner, extraAttempts=6, reason="x").status_code == 400
    outsider = teach.user("ngoai@x.internal", "Người Ngoài")
    refused(grant(outsider, extraAttempts=1, reason="Mất mạng"), 404, "NOT_FOUND")

    row = ok(grant(teach.learner, extraAttempts=1, extraMinutes=15, reason="Mất mạng"))
    assert (row["maxAttempts"], row["extraMinutes"], row["state"]) == (2, 15, "IN_PROGRESS")
    assert bank.row(attempt)["deadline_at"] - before == timedelta(minutes=15)

    sign_in(teach, EMAIL)
    bank.submit(attempt)
    second = bank.start()
    assert second["attemptNo"] == 2
    bank.submit(second)
    refused(teach.client.post(f"/exams/{bank.id}/attempts"), 409, "NO_ATTEMPTS_LEFT")

    sign_in(teach, TEACHER)
    ok(grant(teach.learner, extraAttempts=2, reason="Mất mạng lần nữa"))  # replaces
    logs = rows(
        teach, "SELECT before, after FROM ops.audit_logs WHERE action = 'exam.override' ORDER BY id"
    )
    assert logs[0].before is None and logs[0].after["userId"] == str(teach.learner)
    assert logs[1].before["reason"] == "Mất mạng"
    assert logs[1].after["extraAttempts"] == 2
    assert scalar(teach, "SELECT count(*) FROM exam.exam_overrides") == 1


@pytest.mark.parametrize("action", ["publish", "open", "close", "archive", "results/publish"])
def test_learners_can_change_nothing(world: World, action: str) -> None:
    id_ = exam(world, "Thi")
    refused(act(world, id_, action), 403, "FORBIDDEN")


def test_user_groups_as_candidates(teach: World) -> None:
    """UC-22: a dynamic group reaches whoever fits its criteria now, the learner's side too."""
    bank = Bank(teach)
    id_ = bank.draft
    group = teach.insert(
        "core.user_groups",
        name="Kinh doanh",
        type="DYNAMIC",
        criteria=json.dumps({"departmentIds": [str(teach.sales)]}),
        created_by=teach.instructor,
    )
    after = ok(assign(teach, id_, groupIds=[group]))
    assert after["targets"]["groups"] == [
        {"id": str(group), "name": "Kinh doanh", "type": "DYNAMIC", "candidateCount": 1}
    ]
    teach.user("moi@x.internal", "Người mới", department_id=teach.sales)
    assert read(teach, id_)["candidateCount"] == 2
    unknown = assign(teach, id_, groupIds=[uuid.uuid4()])
    assert ("groupIds", "NOT_FOUND") in codes(refused(unknown, 400, "VALIDATION_FAILED"))
    ok(set_paper(teach, id_, [{"questionId": str(bank.pick()), "points": 2}]))
    ok(act(teach, id_, "publish"))
    sign_in(teach, EMAIL)
    assert id_ in [e["id"] for e in teach.get("/me/exams")["items"]]


def test_cover(teach: World, uploads: dict[str, bytes]) -> None:
    """Its own, else its course's; still open to change once the exam has been taken."""
    bank = Bank(teach)
    path = f"/exams/{bank.draft}/cover"
    before = read(teach, bank.draft)
    assert (before["coverUrl"], before["courseCoverUrl"]) == (None, None)

    ok(teach.client.put(f"/courses/{bank.course}/cover", content=image()))
    [course_key] = uploads
    assert read(teach, bank.draft)["courseCoverUrl"] is None  # waits for publishing
    teach.lessons(bank.course, "PUBLISHED")
    republish(teach, bank.course)
    assert course_key in read(teach, bank.draft)["courseCoverUrl"]
    assert course_key in teach.get("/authoring/exams")["items"][0]["coverUrl"]

    stale = tag(teach, bank.draft)
    after = ok(teach.client.put(path, content=image(fmt="JPEG")))
    own_key = next(key for key in uploads if key.startswith(f"covers/{bank.draft}/"))
    assert own_key in after["coverUrl"]
    assert own_key in teach.get("/authoring/exams")["items"][0]["coverUrl"]
    assert tag(teach, bank.draft) != stale

    assert ok(teach.client.delete(path))["coverUrl"] is None
    refused(teach.client.put(path, content=image(800, 450)), 422, "COVER_TOO_SMALL")
    refused(teach.client.put(path, content=b"not an image"), 422, "COVER_UNREADABLE")

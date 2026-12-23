"""Course reports (UC-21; Figma 351:19203, 351:19651, 351:20106) and the Excel exports."""

from __future__ import annotations

import io
import zipfile
from typing import Any

from course_world import World
from test_course_learners_api import day, rows
from test_course_management_api import sign_in, teaches, with_role
from test_quiz_attempt_api import QuizWorld

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def report_world(world: World) -> tuple[QuizWorld, dict[str, Any]]:
    """The learner took the quiz once (4/10, one question right out of four); two assigned
    learners, one overdue and one done; then the instructor signs in."""
    qw = QuizWorld(world, pass_score=4)
    qw.standard()
    world.execute(
        "INSERT INTO bank.question_topics SELECT id, :t FROM bank.questions WHERE course_id = :c",
        t=qw.topic,
        c=qw.course,
    )
    attempt = qw.start()
    qw.save(attempt, 1, {"response": {"selectedKeys": ["B"]}})
    qw.save(attempt, 2, {"response": {"selectedKeys": ["B"]}})
    qw.save(attempt, 3, {"response": {"selectedKeys": ["A"]}})
    qw.save(attempt, 4, {"response": {"textAnswer": "không biết"}})
    qw.submit(attempt)

    late = world.user("late@x.internal", "Lê Trễ", department_id=world.sales_hn)
    done = world.user("done@x.internal", "Đỗ Xong")
    world.enroll(qw.course, user_id=late, type="ASSIGNED", due_date=day(-2))
    world.enroll(
        qw.course,
        user_id=done,
        type="ASSIGNED",
        due_date=day(5),
        status="COMPLETED",
        completed_at="2026-12-01T00:00:00Z",
        progress_pct=100,
    )
    teaches(world, qw.course)
    with_role(world, world.instructor, "TRAINING_MANAGER")
    sign_in(world, "gv@x.internal")
    return qw, {"late": late, "done": done}


def test_overview(world: World) -> None:
    qw, _ = report_world(world)
    report = world.get(f"/reports/courses/{qw.course}/overview")
    stats = report["stats"]
    assert (stats["learners"], stats["assigned"], stats["selfEnrolled"]) == (3, 2, 1)
    assert (stats["completed"], stats["completedPct"]) == (1, 33.3)
    assert (stats["quizAverage"], stats["quizCount"], stats["quizAttempts"]) == (4.0, 1, 1)
    assert (stats["examGraded"], stats["examPassedPct"]) == (0, None)

    rates = {r["lessonId"]: r for r in report["lessons"]}
    assert len(rates) == 2
    assert rates[str(qw.lesson)]["completed"] == 1  # 4 ≥ pass score 4
    assert rates[str(qw.lesson)]["type"] == "QUIZ"
    [topic] = report["topics"]
    assert (topic["name"], topic["answers"], topic["correctPct"]) == ("Phishing", 4, 25.0)
    assert len(report["questions"]) == 3  # the three answered wrong
    assert all(q["wrongPct"] == 100.0 and q["source"] == "QUIZ" for q in report["questions"])
    assert report["warnings"] == []

    # Filters: how they joined, department, joining dates.
    assigned = world.get(f"/reports/courses/{qw.course}/overview", type="ASSIGNED")
    assert assigned["stats"]["learners"] == 2 and assigned["stats"]["quizAttempts"] == 0
    assert assigned["topics"] == []
    by_department = world.get(
        f"/reports/courses/{qw.course}/overview", departmentId=str(world.sales)
    )
    assert by_department["stats"]["learners"] == 2  # the learner and "late", both in sales HN
    future = world.get(f"/reports/courses/{qw.course}/overview", **{"from": day(1)})
    assert future["stats"]["learners"] == 0
    res = world.client.get(
        f"/reports/courses/{qw.course}/overview", params={"from": day(2), "to": day(1)}
    )
    assert res.status_code == 400


def test_compliance(world: World) -> None:
    qw, people = report_world(world)
    path = f"/reports/courses/{qw.course}/compliance"
    report = world.get(path)
    stats = report["stats"]
    assert (stats["assigned"], stats["withDue"], stats["withoutDue"]) == (2, 2, 0)
    assert (stats["completed"], stats["overdue"], stats["onTrack"]) == (1, 1, 0)
    assert stats["nearestDue"] is None  # the only one still due is overdue
    assert report["counts"] == {"overdue": 1, "notCompleted": 1, "completed": 1}
    [row] = report["items"]
    assert (row["userId"], row["overdueDays"], row["fullName"]) == (
        str(people["late"]),
        2,
        "Lê Trễ",
    )
    assert report["totalCount"] == 1
    names = {d["name"]: d for d in report["departments"]}
    assert names[None]["completedPct"] == 100.0 and names[None]["assigned"] == 1

    completed = world.get(path, state="COMPLETED")
    assert [r["userId"] for r in completed["items"]] == [str(people["done"])]
    assert completed["items"][0]["overdueDays"] is None
    second = world.get(path, state="NOT_COMPLETED", page=2, pageSize=1)
    assert second["items"] == [] and second["totalCount"] == 1


def test_learner_detail(world: World) -> None:
    qw, people = report_world(world)
    report = world.get(f"/reports/courses/{qw.course}/learners/{world.learner}")
    assert report["learner"]["fullName"] == "Nguyễn Minh Anh"
    enrollment = report["enrollment"]
    assert (enrollment["type"], enrollment["requiredTotal"], enrollment["requiredDone"]) == (
        "SELF",
        2,
        1,
    )
    assert report["quizAverage"] == 4.0
    quiz = next(line for line in report["lessons"] if line["lessonId"] == str(qw.lesson))
    assert quiz["status"] == "COMPLETED"
    assert [(a["attemptNo"], a["score"], a["maxScore"]) for a in quiz["quizAttempts"]] == [
        (1, 4.0, 10.0)
    ]
    assert report["exams"] == []

    late = world.get(f"/reports/courses/{qw.course}/learners/{people['late']}")
    assert late["enrollment"]["overdueDays"] == 2 and late["quizAverage"] is None
    stranger = world.user("x@x.internal", "Người ngoài")
    res = world.client.get(f"/reports/courses/{qw.course}/learners/{stranger}")
    assert res.status_code == 404


def sheets(content: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(content)) as book:
        workbook = book.read("xl/workbook.xml").decode()
        return [part.split('"')[0] for part in workbook.split('<sheet name="')[1:]]


def test_exports(world: World) -> None:
    qw, _ = report_world(world)
    res = world.client.get(f"/reports/courses/{qw.course}/export", params={"type": "ASSIGNED"})
    assert res.status_code == 200 and res.headers["content-type"] == XLSX
    assert 'filename="bao-cao-K-1.xlsx"' in res.headers["content-disposition"]
    assert sheets(res.content) == ["Người học", "Theo bài", "Theo topic"]

    res = world.client.get(f"/courses/{qw.course}/learners/export", params={"state": "OVERDUE"})
    assert res.status_code == 200 and res.headers["content-type"] == XLSX
    assert sheets(res.content) == ["Người học"]

    logs = rows(
        world,
        "SELECT after FROM ops.audit_logs WHERE action = 'report.export' ORDER BY created_at",
    )
    assert [(log.after["kind"], log.after["rows"]) for log in logs] == [
        ("course", 2),
        ("learners", 1),
    ]
    assert logs[0].after["filter"]["type"] == "ASSIGNED"


def test_who_may_read(world: World) -> None:
    qw = QuizWorld(world)
    paths = [
        f"/reports/courses/{qw.course}/overview",
        f"/reports/courses/{qw.course}/compliance",
        f"/reports/courses/{qw.course}/export",
        f"/reports/courses/{qw.course}/learners/{world.learner}",
        f"/courses/{qw.course}/learners/export",
    ]
    for path in paths:  # the learner
        assert world.client.get(path).status_code == 403, path
    with_role(world, world.instructor, "INSTRUCTOR")
    sign_in(world, "gv@x.internal")
    for path in paths:  # an instructor who does not teach it
        assert world.client.get(path).status_code == 404, path
    teaches(world, qw.course)
    assert world.client.get(paths[0]).status_code == 200

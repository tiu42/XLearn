"""UC-15 step 6, publishing and publishing again, against PostgreSQL."""

from __future__ import annotations

import uuid
from typing import Any

from course_world import EMAIL, World
from test_checkpoint_api import VideoWorld
from test_checkpoint_authoring_api import content, item, sent
from test_checkpoint_authoring_api import read as read_checkpoints
from test_checkpoint_authoring_api import save as save_checkpoints
from test_course_management_api import sign_in, teaches
from test_course_outline_api import (
    add_lesson,
    add_module,
    doc,
    ok,
    outline,
    patch,
    refused,
    scalar,
    study,
)
from test_course_outline_api import teach as teach
from test_course_teaching_api import rows
from test_exam_list_api import exam
from test_quiz_attempt_api import QuizWorld
from test_quiz_authoring_api import draft, drawn, fixed
from test_quiz_authoring_api import quiz as quiz
from test_quiz_authoring_api import save as save_quiz
from test_slide_authoring_api import document, seen
from test_slide_authoring_api import give as give_slides
from test_slide_lesson_api import give_deck, slide_lesson
from test_video_lesson_api import MINUTE, give_video, video_lesson, watch
from test_video_upload_api import asset, give

TEACHER = "gv@x.internal"


def publish(world: World, course: Any) -> Any:
    return world.client.post(f"/courses/{course}/publish")


def check(world: World, course: Any) -> Any:
    return world.get(f"/authoring/courses/{course}/publish-check")


def as_learner(world: World, path: str) -> Any:
    sign_in(world, EMAIL)
    res = world.client.get(path)
    sign_in(world, TEACHER)
    return res


def write(world: World, lesson: Any, words: str = "Nội dung") -> None:
    ok(patch(world, lesson, body=doc(words)))


def status(world: World, lesson: Any) -> str:
    result: str = scalar(world, "SELECT status FROM content.lessons WHERE id = :l", l=lesson)
    return result


def progress(world: World, lesson: Any) -> Any:
    [row] = rows(world, "SELECT * FROM learning.lesson_progress WHERE lesson_id = :l", l=lesson)
    return row


def enrollment(world: World, course: Any) -> tuple[str, float]:
    [row] = rows(world, "SELECT * FROM learning.enrollments WHERE course_id = :c", c=course)
    return row["status"], float(row["progress_pct"])


def codes(issues: Any) -> list[str]:
    return [issue["code"] for issue in issues]


def new_course(world: World) -> tuple[uuid.UUID, str]:
    """A draft open to everyone, with one empty chapter."""
    course = teaches(world, world.course("Khóa mới", status="DRAFT", published_at=None))
    return course, add_module(world, course, "Chương 1")


def test_a_complete_course_reaches_learners(teach: World) -> None:
    """DRAFT to PUBLISHED, chapters and lessons too; audit log written."""
    course, module = new_course(teach)
    lesson = add_lesson(teach, module, "Bài 1")
    write(teach, lesson)
    slug = teach.get(f"/authoring/courses/{course}")["slug"]
    assert as_learner(teach, f"/course-slugs/{slug}").status_code == 404
    assert check(teach, course) == {
        "canPublish": True,
        "issues": [],
        "skipped": [],
        "changes": [],
    }

    before = teach.client.get(f"/authoring/courses/{course}").headers["ETag"]
    res = publish(teach, course)
    body = ok(res)
    assert (body["status"], body["hasUnpublishedChanges"]) == ("PUBLISHED", False)
    assert body["publishedAt"] is not None
    assert res.headers["ETag"] == teach.client.get(f"/authoring/courses/{course}").headers["ETag"]
    assert res.headers["ETag"] != before
    page = as_learner(teach, f"/course-slugs/{slug}").json()
    assert [[le["title"] for le in m["lessons"]] for m in page["modules"]] == [["Bài 1"]]
    [log] = rows(teach, "SELECT * FROM ops.audit_logs WHERE action = 'course.publish'")
    assert (log["entity_id"], log["actor_user_id"]) == (course, teach.instructor)
    assert (log["before"], log["after"]) == (
        {"status": "DRAFT"},
        {
            "status": "PUBLISHED",
            "lessonIds": [lesson],
            "skippedLessonIds": [],
            "infoFields": [],
            "requestId": None,
        },
    )

    # Again, with nothing new: the first date stays, as the catalog is ordered by it.
    again = ok(publish(teach, course))
    assert again["publishedAt"] == body["publishedAt"]


def test_lists_everything_that_blocks(teach: World) -> None:
    """422 PUBLISH_CHECK_FAILED, one error per problem with its lesson; nothing is written."""
    course, module = new_course(teach)
    text = add_lesson(teach, module, "Văn bản")
    ready = add_lesson(teach, module, "Đã xong")
    write(teach, ready)
    no_video = add_lesson(teach, module, "Chưa có video", "VIDEO")
    busy = add_lesson(teach, module, "Đang xử lý", "VIDEO")
    ok(give(teach, busy, asset(teach, "PROCESSING", processing_pct=64)))
    failed = add_lesson(teach, module, "Video lỗi", "VIDEO")
    ok(give(teach, failed, asset(teach)))
    teach.execute(
        "UPDATE content.media_assets SET status = 'FAILED' WHERE id = "
        "(SELECT draft_video_id FROM content.lessons WHERE id = :l)",
        l=failed,
    )
    no_deck = add_lesson(teach, module, "Chưa có slide", "SLIDES")
    slides = add_lesson(teach, module, "Slide đang xử lý", "SLIDES")
    ok(give_slides(teach, slides, document(teach)))
    ai_deck = add_lesson(teach, module, "Slide AI chưa duyệt", "SLIDES")
    give_deck(teach, uuid.UUID(ai_deck), 3, status="DRAFT")
    empty = add_lesson(teach, module, "Quiz trống", "QUIZ")
    short = add_lesson(teach, module, "Quiz thiếu câu", "QUIZ")
    topic = teach.insert(
        "content.topics", course_id=course, name="Mật khẩu", created_by=teach.instructor
    )
    save_quiz(teach, short, {**draft(teach, short), "slots": [drawn(topic), drawn(topic)]})

    wanted = [
        (text, "TEXT_EMPTY"),
        (no_video, "VIDEO_MISSING"),
        (busy, "VIDEO_PROCESSING"),
        (failed, "VIDEO_FAILED"),
        (no_deck, "SLIDES_MISSING"),
        (slides, "SLIDES_PROCESSING"),
        (ai_deck, "SLIDES_MISSING"),
        (empty, "QUIZ_NO_QUESTIONS"),
        (short, "QUIZ_TOPIC_SHORT"),
    ]
    found = check(teach, course)
    assert found["canPublish"] is False
    assert [(i["lessonId"], i["code"]) for i in found["issues"]] == wanted
    by_lesson = {i["lessonId"]: i for i in found["issues"]}
    assert by_lesson[busy]["processingPct"] == 64
    last = by_lesson[short]
    assert (last["topicName"], last["needed"], last["available"]) == ("Mật khẩu", 2, 0)
    assert (last["lessonTitle"], last["lessonType"]) == ("Quiz thiếu câu", "QUIZ")

    body = refused(publish(teach, course), 422, "PUBLISH_CHECK_FAILED")
    assert body["errors"] == [{"field": f"lessons/{id_}", "code": code} for id_, code in wanted]
    assert teach.get(f"/authoring/courses/{course}")["status"] == "DRAFT"
    assert status(teach, ready) == "DRAFT"
    assert not rows(teach, "SELECT 1 FROM ops.audit_logs")


def test_questions_that_cannot_be_asked_block(teach: World, quiz: QuizWorld) -> None:
    """Retired since, or a pass score above what is left."""
    write(teach, quiz.other)
    first = draft(teach, quiz.lesson)["slots"][0]["questionId"]
    assert check(teach, quiz.course)["canPublish"] is True
    teach.execute("UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=first)
    teach.execute("UPDATE content.quizzes SET pass_score = 11")
    found = check(teach, quiz.course)["issues"]
    assert codes(found) == ["QUIZ_PASS_SCORE_TOO_HIGH", "QUIZ_QUESTION_UNUSABLE"]


def test_in_video_questions_that_cannot_be_asked_block(teach: World) -> None:
    vw = VideoWorld(teach)
    teaches(teach, vw.course)
    question = vw.question()
    vw.checkpoint(MINUTE, question)
    assert check(teach, vw.course)["canPublish"] is True
    teach.execute("UPDATE bank.questions SET status = 'RETIRED' WHERE id = :q", q=question)
    assert codes(check(teach, vw.course)["issues"]) == ["CHECKPOINT_QUESTION_UNUSABLE"]
    ok(give(teach, vw.lesson, asset(teach, duration_ms=30_000)))  # shorter than the checkpoint
    assert codes(check(teach, vw.course)["issues"]) == [
        "CHECKPOINT_OUT_OF_RANGE",
        "CHECKPOINT_QUESTION_UNUSABLE",
    ]


def test_an_unfinished_optional_lesson_does_not_block(teach: World) -> None:
    """It stays DRAFT and out of learners' sight."""
    course, module = new_course(teach)
    done = add_lesson(teach, module, "Xong")
    write(teach, done)
    unfinished = add_lesson(teach, module, "Chưa xong")
    ok(patch(teach, unfinished, isRequired=False))

    found = check(teach, course)
    assert (found["canPublish"], found["issues"]) == (True, [])
    assert [(i["lessonId"], i["code"]) for i in found["skipped"]] == [(unfinished, "TEXT_EMPTY")]
    body = ok(publish(teach, course))
    assert body["hasUnpublishedChanges"] is True
    assert (status(teach, done), status(teach, unfinished)) == ("PUBLISHED", "DRAFT")
    page = as_learner(teach, f"/course-slugs/{body['slug']}").json()
    assert [le["title"] for le in page["modules"][0]["lessons"]] == ["Xong"]


def test_an_optional_lesson_being_edited_keeps_what_learners_have(teach: World) -> None:
    course = teaches(teach, teach.course("Khóa"))
    [text] = teach.lessons(course, "PUBLISHED")
    write(teach, text)
    module = scalar(teach, "SELECT module_id FROM content.lessons WHERE id = :l", l=text)
    video = teach.insert(
        "content.lessons",
        course_id=course,
        module_id=module,
        title="Video",
        type="VIDEO",
        position=5,
        status="PUBLISHED",
        is_required=False,
    )
    give_video(teach, video)
    teach.enroll(course)
    new = asset(teach, "PROCESSING")
    ok(give(teach, video, new))
    ok(publish(teach, course))
    assert as_learner(teach, f"/lessons/{video}").json()["video"]["durationMs"] == MINUTE
    assert scalar(teach, "SELECT draft_video_id FROM content.lessons WHERE id = :l", l=video) == new


def test_needs_a_required_lesson_and_a_valid_completion_rule(teach: World) -> None:
    """A rule with an exam needs its final exam."""
    course, module = new_course(teach)
    assert codes(check(teach, course)["issues"]) == ["NO_REQUIRED_LESSON"]
    lesson = add_lesson(teach, module, "Bài 1")
    write(teach, lesson)
    ok(patch(teach, lesson, isRequired=False))
    body = refused(publish(teach, course), 422, "PUBLISH_CHECK_FAILED")
    assert body["errors"] == [{"field": "course", "code": "NO_REQUIRED_LESSON"}]
    ok(patch(teach, lesson, isRequired=True))

    teach.execute(
        "UPDATE content.courses SET completion_rule = 'PASS_EXAM' WHERE id = :c", c=course
    )
    assert codes(check(teach, course)["issues"]) == ["FINAL_EXAM_MISSING"]
    final = exam(teach, "Cuối khóa", assigned=False, course_id=course, status="ARCHIVED")
    teach.execute("UPDATE content.courses SET final_exam_id = :e WHERE id = :c", e=final, c=course)
    assert codes(check(teach, course)["issues"]) == ["FINAL_EXAM_MISSING"]
    # One still being prepared is enough: it is given to the learners the course will have.
    teach.execute("UPDATE exam.exams SET status = 'DRAFT', published_at = NULL")
    ok(publish(teach, course))


def test_publishes_text_and_video_drafts(teach: World) -> None:
    """Revision, video and allow_seek_forward; the draft columns are cleared."""
    course = teaches(teach, teach.course("Khóa"))
    [text] = teach.lessons(course, "PUBLISHED")
    module = add_module(teach, course, "Video")
    video = add_lesson(teach, module, "Xem", "VIDEO")
    teach.enroll(course)
    write(teach, text, "Bản một")
    new = asset(teach)
    ok(give(teach, video, new))
    ok(patch(teach, video, allowSeekForward=True))
    tag = teach.client.get(f"/authoring/lessons/{text}").headers["ETag"]
    ok(publish(teach, course))

    def body() -> str:
        blocks = as_learner(teach, f"/lessons/{text}").json()["body"]["content"]
        words: str = blocks[0]["content"][0]["text"]
        return words

    assert body() == "Bản một"
    # A form left open on the draft has to be loaded again.
    stale = teach.client.patch(f"/lessons/{text}", json={"title": "X"}, headers={"If-Match": tag})
    refused(stale, 412, "PRECONDITION_FAILED")
    played = as_learner(teach, f"/lessons/{video}").json()["video"]
    assert (played["durationMs"], played["allowSeekForward"]) == (5000, True)
    query = "SELECT * FROM content.lessons WHERE course_id = :c"
    for row in rows(teach, query, c=course):
        assert row["draft_revision_id"] is row["draft_video_id"] is None
        assert row["draft_allow_seek_forward"] is None
    query = "SELECT published_at FROM content.lesson_revisions WHERE lesson_id = :l"
    assert scalar(teach, query, l=text) is not None

    write(teach, text, "Bản hai")
    assert body() == "Bản một"
    ok(publish(teach, course))
    assert body() == "Bản hai"
    assert teach.get(f"/authoring/courses/{course}")["hasUnpublishedChanges"] is False
    [resource] = rows(teach, "SELECT media_asset_id FROM content.resources")
    assert resource["media_asset_id"] == new


def test_publishes_in_video_questions(teach: World) -> None:
    """New questions and versions, dropped rows REMOVED, a replaced question asked afresh."""
    vw = VideoWorld(teach, allow_seek_forward=True)
    teaches(teach, vw.course)
    edited, dropped, replaced = vw.question(), vw.question(), vw.question()
    kept_at = vw.checkpoint(MINUTE, edited)
    dropped_at = vw.checkpoint(2 * MINUTE, dropped)
    replaced_at = vw.checkpoint(3 * MINUTE, replaced)
    sign_in(teach, EMAIL)
    vw.answer(replaced_at, skipped=True)
    sign_in(teach, TEACHER)

    keep, _, change = sent(read_checkpoints(vw))
    other = vw.question()
    ok(
        save_checkpoints(
            vw,
            [
                {**keep, "question": content("Sửa lại?"), "allowSkip": False},
                {**change, "questionId": str(other)},
                item(4 * MINUTE, question=content("Mới tinh?", type="TRUE_FALSE")),
            ],
        )
    )
    questions = scalar(teach, "SELECT count(*) FROM bank.questions")
    ok(publish(teach, vw.course))

    assert scalar(teach, "SELECT count(*) FROM bank.questions") == questions + 1
    query = """
        SELECT q.*, v.stem, v.version_no FROM bank.questions q
        JOIN bank.question_versions v ON v.id = q.current_version_id
        JOIN content.video_checkpoints c ON c.question_id = q.id
        WHERE c.status = 'ACTIVE' ORDER BY c.at_ms
    """
    first, second, third = rows(teach, query)
    assert (first["id"], first["stem"], first["version_no"]) == (edited, "Sửa lại?", 2)
    assert (second["id"], second["version_no"]) == (other, 1)
    assert (third["stem"], third["type"], third["status"], third["usage"], third["source"]) == (
        "Mới tinh?",
        "TRUE_FALSE",
        "APPROVED",
        "PRACTICE",
        "MANUAL",
    )
    query = "SELECT id FROM content.video_checkpoints WHERE status = 'REMOVED'"
    assert {row["id"] for row in rows(teach, query)} == {dropped_at, replaced_at}

    sign_in(teach, EMAIL)
    markers = vw.markers()
    assert [(m["atMs"], m["allowSkip"], m["state"]) for m in markers] == [
        (MINUTE, False, "PENDING"),
        (3 * MINUTE, True, "PENDING"),  # skipped before, but asks something else now
        (4 * MINUTE, True, "PENDING"),
    ]
    assert markers[0]["id"] == str(kept_at)
    sign_in(teach, TEACHER)
    assert [row["isEdited"] for row in read_checkpoints(vw)] == [False] * 3
    # Nothing is made twice.
    ok(publish(teach, vw.course))
    assert scalar(teach, "SELECT count(*) FROM bank.questions") == questions + 1


def test_publishes_the_draft_deck(teach: World) -> None:
    """ACCEPTED, and the one before SUPERSEDED."""
    course = teaches(teach, teach.course("Khóa"))
    lesson = slide_lesson(teach, course)
    give_deck(teach, lesson, 2)
    teach.enroll(course)
    file = document(teach, "READY")
    give_deck(teach, lesson, 3, version=2, status="DRAFT", source_media_asset_id=file)
    assert len(seen(teach, lesson)) == 2
    ok(publish(teach, course))
    assert len(seen(teach, lesson)) == 3
    decks = rows(teach, "SELECT * FROM content.slide_decks ORDER BY version")
    assert [deck["status"] for deck in decks] == ["SUPERSEDED", "ACCEPTED"]
    assert decks[1]["accepted_by"] == teach.instructor
    assert decks[1]["accepted_at"] is not None


def test_publishes_the_quiz_draft(teach: World, quiz: QuizWorld) -> None:
    """Settings and questions; the quiz grade and completion are worked out again."""
    write(teach, quiz.other)
    study(teach, quiz.other, quiz.enrollment, "COMPLETED")
    now = draft(teach, quiz.lesson)
    added = quiz.question("TRUE_FALSE", "Thêm", options=[("Đúng", True), ("Sai", False)])
    settings = {**now["settings"], "gradingMethod": "LAST", "passScore": 5, "maxAttempts": 4}
    slots = [fixed(added, 3), now["slots"][0], now["slots"][2]]  # 3 + 4 + 1 points
    save_quiz(teach, quiz.lesson, {"settings": settings, "slots": slots})
    ok(publish(teach, quiz.course))
    assert draft(teach, quiz.lesson) == {"settings": settings, "slots": slots}
    assert scalar(teach, "SELECT count(*) FROM content.lessons WHERE draft_quiz IS NOT NULL") == 0

    def do(*answers: tuple[int, str]) -> None:
        sign_in(teach, EMAIL)
        attempt = quiz.start()
        for position, key in answers:
            quiz.save(attempt, position, {"response": {"selectedKeys": [key]}})
        quiz.submit(attempt)
        sign_in(teach, TEACHER)

    do((1, "A"), (3, "B"))  # 3 + 1
    do((1, "A"))  # 3
    assert (progress(teach, quiz.lesson)["quiz_grade"], enrollment(teach, quiz.course)) == (
        3,
        ("ACTIVE", 50),
    )

    # The questions are locked now; the settings decide what the attempts are worth.
    changed = {**settings, "gradingMethod": "HIGHEST", "passScore": 4}
    save_quiz(teach, quiz.lesson, {"settings": changed, "slots": slots})
    before = rows(teach, "SELECT id FROM content.quiz_slots ORDER BY position")
    ok(publish(teach, quiz.course))
    assert rows(teach, "SELECT id FROM content.quiz_slots ORDER BY position") == before
    row = progress(teach, quiz.lesson)
    assert (row["quiz_grade"], row["status"]) == (4, "COMPLETED")
    assert row["completed_at"] is not None
    assert enrollment(teach, quiz.course) == ("COMPLETED", 100)
    query = "SELECT passed FROM learning.quiz_attempts ORDER BY attempt_no"
    assert [r["passed"] for r in rows(teach, query)] == [True, False]

    # Harder again: finished stays finished.
    harder = {**changed, "passScore": 8}
    save_quiz(teach, quiz.lesson, {"settings": harder, "slots": slots})
    ok(publish(teach, quiz.course))
    assert progress(teach, quiz.lesson)["status"] == "COMPLETED"
    assert enrollment(teach, quiz.course) == ("COMPLETED", 100)


def test_publishing_again_keeps_progress(teach: World) -> None:
    """Finished lessons and completed enrollments stay; the percentage is recounted."""
    course = teaches(teach, teach.course("Khóa"))
    one, two = teach.lessons(course, "PUBLISHED", "PUBLISHED")
    write(teach, one, "Sửa một")
    write(teach, two, "Sửa hai")
    active = teach.enroll(course, progress_pct=50)
    study(teach, one, active, "COMPLETED")
    finished = teach.enroll(
        course,
        user_id=teach.instructor,
        status="COMPLETED",
        progress_pct=100,
        completed_at="2026-12-01T00:00:00Z",
    )
    [module] = outline(teach, course)["modules"]
    for title in ("Ba", "Bốn"):
        write(teach, add_lesson(teach, module["id"], title))
    assert progress(teach, one)["status"] == "COMPLETED"
    ok(publish(teach, course))
    assert progress(teach, one)["status"] == "COMPLETED"
    found = {r["id"]: r for r in rows(teach, "SELECT * FROM learning.enrollments")}
    assert (found[active]["status"], found[active]["progress_pct"]) == ("ACTIVE", 25)
    assert (found[finished]["status"], found[finished]["progress_pct"]) == ("COMPLETED", 100)


def test_a_replaced_video_starts_over_for_the_unfinished(teach: World) -> None:
    """Finished learners keep their completion."""
    course = teaches(teach, teach.course("Khóa"))
    lesson = video_lesson(teach, course)
    give_video(teach, lesson)
    teach.enroll(course)
    done = teach.enroll(course, user_id=teach.instructor)
    teach.execute(
        "INSERT INTO learning.lesson_progress "
        "(user_id, lesson_id, enrollment_id, status, watched_ms, max_position_ms) "
        "VALUES (:u, :l, :e, 'COMPLETED', 60000, 60000)",
        u=teach.instructor,
        l=lesson,
        e=done,
    )
    sign_in(teach, EMAIL)
    watch(teach, lesson, (0, 30_000))
    sign_in(teach, TEACHER)

    def of(user: uuid.UUID) -> Any:
        [row] = rows(teach, "SELECT * FROM learning.lesson_progress WHERE user_id = :u", u=user)
        return row["status"], row["watched_ms"], row["max_position_ms"]

    # Other changes to the lesson leave it alone.
    ok(patch(teach, lesson, allowSeekForward=True))
    ok(publish(teach, course))
    assert of(teach.learner) == ("IN_PROGRESS", 30_000, 30_000)

    ok(give(teach, lesson, asset(teach, duration_ms=40_000)))
    ok(publish(teach, course))
    assert of(teach.learner) == ("IN_PROGRESS", 0, 0)
    assert of(teach.instructor) == ("COMPLETED", 60_000, 60_000)
    sign_in(teach, EMAIL)
    assert watch(teach, lesson, (0, 10_000))["status"] == "IN_PROGRESS"


def test_only_those_who_manage_the_course_can_publish(teach: World) -> None:
    """404 for others, 403 for learners."""
    course = teach.course("Của người khác")
    path = f"/authoring/courses/{course}/publish-check"
    assert publish(teach, course).status_code == 404
    assert teach.client.get(path).status_code == 404
    sign_in(teach, EMAIL)
    assert publish(teach, course).status_code == 403
    assert teach.client.get(path).status_code == 403


def test_an_archived_course_cannot_be_published(teach: World) -> None:
    """It is unarchived instead."""
    course = teaches(teach, teach.course("Khóa"))
    [lesson] = teach.lessons(course, "PUBLISHED")
    write(teach, lesson)
    ok(teach.client.post(f"/courses/{course}/archive"))
    refused(publish(teach, course), 409, "COURSE_ARCHIVED")
    ok(teach.client.post(f"/courses/{course}/unarchive"))
    ok(publish(teach, course))

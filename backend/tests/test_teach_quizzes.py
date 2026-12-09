import pytest
from test_auth import bearer, tokens
from test_quiz import _all_right, _start, _url
from test_quiz import quiz as quiz  # noqa: F401 (fixture dùng lại)
from test_teach_content import _lesson, _section
from test_teach_courses import course, users  # noqa: F401 (fixture dùng lại)


@pytest.fixture
def gv(users):
    return users["gv@x.dev"]


@pytest.fixture
def qurl(client, gv, course):
    """URL soạn một bài kiểm tra mới (chưa có câu hỏi) trong khóa của gv."""
    sec = _section(client, gv, course["id"])
    lesson = _lesson(client, gv, course["id"], sec["id"], lesson_type="quiz", title="Kiểm tra PPE")
    return f"/teach/courses/{course['id']}/quizzes/{lesson['id']}"


def _body(**extra):
    return {"title": "Kiểm tra PPE", "is_graded": True, "pass_score_percent": 80, "time_limit_seconds": 900,
            "max_attempts": 2, "shuffle_questions": True, "review_policy": "after_close",
            "opens_at": "2026-10-12T01:00:00Z", "closes_at": "2026-10-20T10:00:00Z",
            "questions": [
                {"question_type": "single_choice", "content": " Khu dập cần PPE nào? ", "points": 1,
                 "explanation": "Vì có vật văng", "options": [
                     {"content": "Mũ, kính, nút tai", "is_correct": True}, {"content": "Chỉ găng tay"}]},
                {"question_type": "multiple_choice", "content": "Khu hàn?", "points": 2, "options": [
                    {"content": "Mặt nạ hàn", "is_correct": True}, {"content": "Nút tai"},
                    {"content": "Áo chống cháy", "is_correct": True}]},
                {"question_type": "true_false", "content": "Kính nứt vẫn dùng được", "options": [
                    {"content": "Đúng"}, {"content": "Sai", "is_correct": True}]},
                {"question_type": "short_text", "content": "Báo hỏng qua kênh nào?", "options": [
                    {"content": "Phiếu yêu cầu"}, {"content": " Phiếu yêu cầu thiết bị "}]},
            ], **extra}


def _save(client, headers, url, body, expect=200):
    r = client.put(url, json=body, headers=headers)
    assert r.status_code == expect, r.text
    return r.json()


def _as_input(detail):
    """Chuyển kết quả GET thành body PUT (giữ id)."""
    keys = ("title", "is_graded", "pass_score_percent", "time_limit_seconds", "max_attempts", "shuffle_questions",
            "opens_at", "closes_at", "review_policy")
    return {**{k: detail[k] for k in keys}, "questions": [
        {k: q[k] for k in ("id", "question_type", "content", "explanation", "points")}
        | {"options": [dict(o) for o in q["options"]]} for q in detail["questions"]]}


# --------------------------------------------------------------------------- #
# Xem, lưu
# --------------------------------------------------------------------------- #
def test_bai_kiem_tra_moi_chua_co_cau_hoi(client, gv, qurl):
    r = client.get(qurl, headers=gv)
    assert r.status_code == 200, r.text
    x = r.json()
    assert (x["title"], x["questions"], x["attempt_count"], x["can_edit"]) == ("Kiểm tra PPE", [], 0, True)
    assert (x["review_policy"], x["shuffle_questions"], x["opens_at"]) == ("after_submit", False, None)


def test_luu_cau_hoi_va_cai_dat(client, gv, qurl, course):
    x = _save(client, gv, qurl, _body(title="Kiểm tra cuối"))
    assert x["title"] == "Kiểm tra cuối" and x["is_graded"] and x["pass_score_percent"] == 80
    assert (x["time_limit_seconds"], x["max_attempts"], x["shuffle_questions"], x["review_policy"]) == \
        (900, 2, True, "after_close")
    assert x["opens_at"].startswith("2026-10-12T01:00") and x["closes_at"].startswith("2026-10-20T10:00")
    qs = x["questions"]
    assert [q["question_type"] for q in qs] == ["single_choice", "multiple_choice", "true_false", "short_text"]
    assert qs[0]["content"] == "Khu dập cần PPE nào?" and qs[0]["explanation"] == "Vì có vật văng"
    assert [o["is_correct"] for o in qs[1]["options"]] == [True, False, True]
    # Tự luận ngắn: mọi đáp án chấp nhận đều đúng, bỏ khoảng trắng thừa
    assert [(o["content"], o["is_correct"]) for o in qs[3]["options"]] == \
        [("Phiếu yêu cầu", True), ("Phiếu yêu cầu thiết bị", True)]
    assert client.get(qurl, headers=gv).json() == x

    # Trang nội dung khóa thấy số câu + cài đặt mới
    lessons = client.get(f"/teach/courses/{course['id']}/content", headers=gv).json()["sections"][-1]["lessons"]
    assert lessons[0]["title"] == "Kiểm tra cuối" and lessons[0]["quiz"]["question_count"] == 4


def test_sua_sap_xep_xoa_cau_hoi_giu_id(client, gv, qurl):
    x = _save(client, gv, qurl, _body())
    body = _as_input(x)
    single, multi, tf, text = body["questions"]
    single["content"] = "Câu đã sửa"
    single["options"][1]["is_correct"], single["options"][0]["is_correct"] = True, False
    multi["options"].pop(1)  # bỏ phương án
    multi["options"].append({"content": "Găng tay chịu nhiệt", "is_correct": True})
    body["questions"] = [text, single, multi, {"question_type": "single_choice", "content": "Mới",
                                               "options": [{"content": "A"}, {"content": "B"}]}]  # bỏ câu đúng/sai

    y = _save(client, gv, qurl, body)
    qs = y["questions"]
    assert [q["id"] for q in qs[:3]] == [text["id"], single["id"], multi["id"]] and qs[3]["id"] not in \
        {q["id"] for q in x["questions"]}
    assert qs[1]["content"] == "Câu đã sửa" and [o["is_correct"] for o in qs[1]["options"]] == [False, True]
    assert [o["content"] for o in qs[2]["options"]] == ["Mặt nạ hàn", "Áo chống cháy", "Găng tay chịu nhiệt"]
    assert qs[2]["options"][0]["id"] == multi["options"][0]["id"]
    # Câu chưa có đáp án đúng vẫn lưu được (soạn dở)
    assert not any(o["is_correct"] for o in qs[3]["options"])


def test_doi_dang_cau_chua_ai_tra_loi(client, gv, qurl):
    body = _as_input(_save(client, gv, qurl, _body()))
    q = body["questions"][0]
    q["question_type"], q["options"] = "short_text", [{"content": "Mũ bảo hộ"}]
    x = _save(client, gv, qurl, body)
    assert x["questions"][0]["question_type"] == "short_text" and x["questions"][0]["options"][0]["is_correct"]


@pytest.mark.parametrize("change, detail", [
    (lambda b: b["questions"][0].update(content="  "), "Câu 1: chưa nhập nội dung câu hỏi"),
    (lambda b: b["questions"][0]["options"].pop(), "Câu 1: cần ít nhất 2 phương án"),
    (lambda b: b["questions"][0]["options"][1].update(is_correct=True), "Câu 1: chỉ được có một đáp án đúng"),
    (lambda b: b["questions"][1]["options"][2].update(content=""), "Câu 2: còn phương án để trống"),
    (lambda b: b["questions"][2]["options"].append({"content": "Không rõ"}),
     "Câu 3: câu đúng / sai có đúng 2 phương án"),
    (lambda b: b["questions"][3].update(options=[]), "Câu 4: cần ít nhất một đáp án chấp nhận"),
    (lambda b: b["questions"][3]["options"].append({"content": " "}), "Câu 4: còn đáp án chấp nhận để trống"),
    (lambda b: b.update(closes_at="2026-10-12T01:00:00Z"), "Giờ đóng phải sau giờ mở"),
])
def test_du_lieu_sai_bi_422(client, gv, qurl, change, detail):
    body = _body()
    change(body)
    assert client.put(qurl, json=body, headers=gv).json()["detail"] == detail


def test_id_khong_thuoc_bai_bi_422(client, gv, qurl):
    body = _as_input(_save(client, gv, qurl, _body()))
    other = body["questions"][1]["options"][0]["id"]
    body["questions"][0]["options"][0]["id"] = other  # phương án của câu khác
    r = client.put(qurl, json=body, headers=gv)
    assert r.status_code == 422 and r.json()["detail"] == "Câu 1: phương án không thuộc câu hỏi này"

    body = _body()
    body["questions"][0]["id"] = 999_999
    r = client.put(qurl, json=body, headers=gv)
    assert r.status_code == 422 and r.json()["detail"] == "Câu 1: câu hỏi không thuộc bài kiểm tra này"


@pytest.mark.parametrize("body", [
    {"title": ""}, {"pass_score_percent": 101}, {"max_attempts": 0}, {"time_limit_seconds": 0},
    {"review_policy": "sometimes"},
])
def test_cai_dat_sai_bi_422(client, gv, qurl, body):
    assert client.put(qurl, json=_body(**body), headers=gv).status_code == 422


# --------------------------------------------------------------------------- #
# Quyền
# --------------------------------------------------------------------------- #
def test_tro_giang_chi_xem(client, users, gv, qurl):
    _save(client, gv, qurl, _body())
    r = client.get(qurl, headers=users["tg@x.dev"])
    assert r.status_code == 200 and r.json()["can_edit"] is False and len(r.json()["questions"]) == 4
    r = client.put(qurl, json=_body(), headers=users["tg@x.dev"])
    assert r.status_code == 403 and r.json()["detail"] == "Trợ giảng không được sửa nội dung khóa học"
    assert client.get(qurl, headers=users["gv2@x.dev"]).status_code == 403
    assert client.get(qurl, headers=users["hv@x.dev"]).status_code == 403
    assert client.put(qurl, json=_body(), headers=users["admin@x.dev"]).status_code == 200


def test_khong_phai_bai_kiem_tra_hoac_da_xoa_bi_404(client, gv, course, qurl):
    sec = _section(client, gv, course["id"])
    page = _lesson(client, gv, course["id"], sec["id"], content="Nội dung")
    base = f"/teach/courses/{course['id']}"
    assert client.get(f"{base}/quizzes/{page['id']}", headers=gv).status_code == 404
    assert client.delete(f"{base}/lessons/{qurl.rsplit('/', 1)[1]}", headers=gv).status_code == 204
    r = client.get(qurl, headers=gv)
    assert r.status_code == 404 and r.json()["detail"] == "Không tìm thấy bài kiểm tra"


# --------------------------------------------------------------------------- #
# Đã có học viên làm bài
# --------------------------------------------------------------------------- #
@pytest.fixture
def answered(client, quiz, seeded_db, sqlite_engine):
    """Quiz của test_quiz (gv phụ trách), hv đã lưu bài làm mọi câu. Trả về (headers gv, url, chi tiết)."""
    from sqlalchemy.orm import Session

    from app.models import CourseInstructor

    with Session(sqlite_engine) as s:
        s.add(CourseInstructor(course_id=quiz["course"], user_id=seeded_db["gv@x.dev"], instructor_role="owner"))
        s.commit()
    hv = bearer(tokens(client, "hv@x.dev")["access_token"])
    attempt = _start(client, hv, quiz)
    r = client.put(_url(quiz, f"/attempts/{attempt['id']}/answers"), json=_all_right(quiz), headers=hv)
    assert r.status_code == 200, r.text
    gv = bearer(tokens(client, "gv@x.dev")["access_token"])
    url = f"/teach/courses/{quiz['course']}/quizzes/{quiz['quiz']}"
    detail = client.get(url, headers=gv).json()
    return gv, url, detail


def test_cau_da_tra_loi_duoc_sua_noi_dung(client, answered):
    gv, url, x = answered
    assert x["attempt_count"] == 1 and all(q["answered"] for q in x["questions"])
    body = _as_input(x)
    body["questions"][0]["content"] = "Đề đã sửa"
    body["questions"][0]["points"] = 0
    body["questions"][1]["options"].append({"content": "D"})  # thêm phương án vẫn được
    y = _save(client, gv, url, body)
    assert y["questions"][0]["content"] == "Đề đã sửa" and len(y["questions"][1]["options"]) == 4


def test_khong_xoa_cau_da_tra_loi(client, answered):
    gv, url, x = answered
    body = _as_input(x)
    body["questions"].pop(0)
    r = client.put(url, json=body, headers=gv)
    assert r.status_code == 409 and r.json()["detail"].startswith("Câu “Một” đã có học viên trả lời")


def test_khong_xoa_phuong_an_da_chon_nhung_xoa_duoc_phuong_an_khac(client, answered):
    gv, url, x = answered
    body = _as_input(x)
    body["questions"][1]["options"].pop(0)  # hv đã chọn A ở câu nhiều đáp án
    r = client.put(url, json=body, headers=gv)
    assert r.status_code == 409 and r.json()["detail"].startswith("Câu 2: phương án “A” đã có học viên chọn")

    body = _as_input(x)
    body["questions"][1]["options"].pop(1)  # B chưa ai chọn
    assert len(_save(client, gv, url, body)["questions"][1]["options"]) == 2


def test_khong_doi_dang_cau_da_tra_loi(client, answered):
    gv, url, x = answered
    body = _as_input(x)
    body["questions"][3]["question_type"] = "single_choice"  # câu tự luận đã có bài làm
    body["questions"][3]["options"][0]["is_correct"] = True
    r = client.put(url, json=body, headers=gv)
    assert r.status_code == 409 and r.json()["detail"] == "Câu 4 đã có học viên trả lời nên không đổi được dạng câu"

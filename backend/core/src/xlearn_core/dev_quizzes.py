"""Sample quizzes for ``seed-dev`` (UC-08), until instructors can build them (UC-16, UC-19).

Each quiz lesson of the sample courses gets its settings, its questions (APPROVED, in the
course's question bank) and a description, by lesson title; other quiz lessons get SAMPLE.
"""

from __future__ import annotations

from dataclasses import dataclass

from xlearn_core.common.db.models.bank import QuestionType
from xlearn_core.common.db.models.content import QuizGradingMethod, QuizReviewPolicy
from xlearn_core.dev_lesson_texts import Node, p

SINGLE, MULTI, TRUE_FALSE, FILL = (
    QuestionType.SINGLE,
    QuestionType.MULTI,
    QuestionType.TRUE_FALSE,
    QuestionType.FILL,
)


@dataclass(frozen=True)
class SeedQuestion:
    type: QuestionType
    stem: str
    # (text, is it right) for SINGLE / MULTI / TRUE_FALSE.
    options: tuple[tuple[str, bool], ...] = ()
    accepted: tuple[str, ...] = ()  # FILL
    explanation: str | None = None
    points: float = 1


def tf(stem: str, true: bool, explanation: str) -> SeedQuestion:
    return SeedQuestion(TRUE_FALSE, stem, (("Đúng", true), ("Sai", not true)), (), explanation)


@dataclass(frozen=True)
class SeedQuiz:
    about: tuple[Node, ...]
    fixed: tuple[SeedQuestion, ...]
    # Questions of one topic, and how many random slots draw from it (UC-08 step 2).
    topic: str | None = None
    pool: tuple[SeedQuestion, ...] = ()
    random_slots: int = 0
    time_limit_minutes: int | None = None
    max_attempts: int | None = None
    grading_method: QuizGradingMethod = QuizGradingMethod.HIGHEST
    pass_score: float = 0
    shuffle_questions: bool = False
    review_policy: QuizReviewPolicy = QuizReviewPolicy.AFTER_SUBMIT
    review_show_explanation: bool = True


PHISHING = SeedQuiz(
    about=(
        p(
            "10 câu trắc nghiệm về nhận diện email, liên kết và tệp đính kèm nguy hiểm. "
            "Đạt từ 7/10 điểm để hoàn thành bài học."
        ),
    ),
    fixed=(
        SeedQuestion(
            SINGLE,
            "Dấu hiệu đáng ngờ nhất của email gửi từ “it-support@cornpany.vn” là gì?",
            (
                ("Email có chữ ký của phòng CNTT", False),
                ("Tên miền “cornpany.vn” – chữ “m” bị thay bằng “rn”", True),
                ("Email được gửi vào giờ hành chính", False),
                ("Email có logo công ty", False),
            ),
            explanation="Kẻ gian thay chữ “m” bằng “rn” để tên miền trông giống tên miền thật.",
        ),
        SeedQuestion(
            SINGLE,
            "Khi nhận email yêu cầu cập nhật tài khoản lương qua đường link, bạn nên làm gì "
            "đầu tiên?",
            (
                ("Bấm link để kiểm tra trang có giống trang thật không", False),
                ("Không bấm link, liên hệ phòng Nhân sự qua kênh chính thức", True),
                ("Trả lời email để hỏi lại người gửi", False),
                ("Chuyển tiếp cho đồng nghiệp cùng kiểm tra", False),
            ),
            explanation="Chỉ cần mở trang giả là có thể bị đánh cắp phiên đăng nhập. Luôn xác "
            "minh qua kênh do bạn chủ động liên hệ.",
        ),
        SeedQuestion(
            MULTI,
            "Những dấu hiệu nào thường gặp trong email lừa đảo? (Chọn tất cả đáp án đúng)",
            (
                ("Giục làm ngay, dọa khóa tài khoản", True),
                ("Tên người gửi đúng nhưng địa chỉ email lạ", True),
                ("Gửi từ hộp thư nội bộ quen thuộc, nội dung đúng quy trình", False),
                ("Đính kèm tệp nén hoặc tệp có macro", True),
            ),
            explanation="Sự gấp gáp, địa chỉ lạ và tệp đính kèm bất thường là ba dấu hiệu phổ "
            "biến nhất.",
        ),
        tf(
            "Email có logo và chữ ký đúng mẫu của công ty thì chắc chắn là email thật.",
            False,
            "Logo và chữ ký rất dễ sao chép; hãy kiểm tra địa chỉ gửi và đường link.",
        ),
        SeedQuestion(
            FILL,
            "Khi nghi ngờ một email lừa đảo, bạn báo cho bộ phận nào? (viết tắt hoặc tên đầy đủ)",
            accepted=("CNTT", "Công nghệ thông tin", "IT"),
            explanation="Phòng CNTT xử lý sự cố an toàn thông tin và chặn email cho cả công ty.",
        ),
        SeedQuestion(
            SINGLE,
            "Rê chuột lên đường link trong email (không bấm) giúp bạn biết điều gì?",
            (
                ("Địa chỉ thật mà link sẽ mở", True),
                ("Người gửi có trong danh bạ không", False),
                ("Link đã được quét virus chưa", False),
            ),
            explanation="Chữ hiển thị có thể khác địa chỉ thật; rê chuột để xem địa chỉ đích.",
        ),
        tf(
            "Tệp “HoaDon.pdf.exe” là một tệp PDF an toàn.",
            False,
            "Phần mở rộng cuối cùng là “.exe”: đó là chương trình chạy được, không phải PDF.",
        ),
        SeedQuestion(
            SINGLE,
            "Bạn lỡ nhập mật khẩu vào một trang giả. Việc cần làm ngay là gì?",
            (
                ("Đợi xem có chuyện gì xảy ra không", False),
                ("Đổi mật khẩu ngay và báo phòng CNTT", True),
                ("Xóa email đó để không ai thấy", False),
            ),
            explanation="Đổi mật khẩu sớm giới hạn thiệt hại; phòng CNTT cần biết để kiểm tra "
            "tài khoản và chặn trang giả.",
        ),
    ),
    topic="Nhận diện email lừa đảo",
    pool=(
        tf(
            "Ngân hàng có thể yêu cầu bạn gửi mã OTP qua email.",
            False,
            "Không tổ chức uy tín nào xin mã OTP qua email hay điện thoại.",
        ),
        tf(
            "Bạn nên báo email đáng ngờ dù đã xóa nó.",
            True,
            "Đồng nghiệp khác có thể cũng nhận được email đó.",
        ),
        SeedQuestion(
            SINGLE,
            "Email từ “giám đốc” nhờ mua gấp thẻ cào và gửi mã. Đây là kiểu lừa đảo nào?",
            (
                ("Mạo danh lãnh đạo (CEO fraud)", True),
                ("Thư rác quảng cáo", False),
                ("Lỗi hệ thống email", False),
            ),
            explanation="Kẻ gian giả danh người có quyền để tạo áp lực làm ngay.",
        ),
        SeedQuestion(
            SINGLE,
            "Cách an toàn nhất để mở tài liệu chia sẻ qua link lạ là gì?",
            (
                ("Mở trên điện thoại cá nhân", False),
                ("Hỏi lại người gửi qua kênh khác trước khi mở", True),
                ("Mở trong chế độ ẩn danh của trình duyệt", False),
            ),
            explanation="Chế độ ẩn danh hay thiết bị khác không chặn được trang giả.",
        ),
    ),
    random_slots=2,
    time_limit_minutes=20,
    max_attempts=3,
    grading_method=QuizGradingMethod.HIGHEST,
    pass_score=7,
)

WRITING = SeedQuiz(
    about=(p("5 câu ôn nhanh chương 1. Làm bao nhiêu lần cũng được; đạt 3/5 điểm để hoàn thành."),),
    fixed=(
        tf(
            "Email công việc nên đặt ý chính ở câu đầu tiên.",
            True,
            "Người đọc bận thường chỉ đọc vài dòng đầu.",
        ),
        SeedQuestion(
            SINGLE,
            "Tiêu đề email nào rõ ràng nhất?",
            (
                ("Gửi anh", False),
                ("Báo cáo doanh số tháng 11 – cần duyệt trước 15/12", True),
                ("Quan trọng!!!", False),
            ),
            explanation="Tiêu đề tốt nói rõ nội dung và việc người nhận cần làm.",
        ),
        SeedQuestion(
            MULTI,
            "Những cách nào làm tin nhắn công việc ngắn gọn hơn? (Chọn tất cả đáp án đúng)",
            (
                ("Bỏ lời chào dài dòng", True),
                ("Gộp nhiều ý vào một câu dài", False),
                ("Dùng gạch đầu dòng cho các việc cần làm", True),
            ),
            explanation="Câu ngắn và danh sách giúp người đọc nắm việc nhanh.",
        ),
        SeedQuestion(
            FILL,
            "Điền từ còn thiếu vào câu kết email cần người nhận hồi âm: “Vui lòng ____ trước "
            "thứ Sáu.”",
            accepted=("phản hồi", "trả lời"),
            explanation="Nêu rõ việc cần làm và hạn chót.",
        ),
        tf(
            "Nên “trả lời tất cả” khi chỉ một người cần biết câu trả lời.",
            False,
            "“Trả lời tất cả” làm đầy hộp thư của những người không liên quan.",
        ),
    ),
    grading_method=QuizGradingMethod.LAST,
    pass_score=3,
    shuffle_questions=True,
)

SAMPLE = SeedQuiz(
    about=(p("Quiz mẫu dùng khi phát triển: 3 câu, chỉ hiện điểm sau khi nộp."),),
    fixed=(
        tf("Quiz này có 3 câu.", True, "Đúng vậy."),
        tf("Câu hỏi giữa video là điều kiện hoàn thành bài.", False, "Q-07: không phải."),
        SeedQuestion(
            SINGLE,
            "Bài quiz hoàn thành khi nào?",
            (
                ("Khi mở bài", False),
                ("Khi điểm bài đạt điểm đạt", True),
                ("Khi làm hết số lượt", False),
            ),
            explanation="Q-07.",
        ),
    ),
    max_attempts=2,
    pass_score=2,
    review_policy=QuizReviewPolicy.NEVER,
)

QUIZZES: dict[str, SeedQuiz] = {
    "Kiểm tra cuối chương 2": PHISHING,
    "Kiểm tra nhanh chương 1": WRITING,
}

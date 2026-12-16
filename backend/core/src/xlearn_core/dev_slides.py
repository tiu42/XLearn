"""Slide decks of the sample slide lessons, as if an instructor had uploaded a file (UC-16).

The page images are in dev_slide_images/<deck>/<page>.webp. They show the texts below: change
both together.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from xlearn_core.dev_lesson_texts import Node, h2, p, ul

IMAGES = Path(__file__).parent / "dev_slide_images"


@dataclass(frozen=True)
class SeedSlide:
    title: str
    text: str  # below the title
    notes: str | None = None


@dataclass(frozen=True)
class SeedDeck:
    name: str  # folder in IMAGES
    slides: tuple[SeedSlide, ...]
    about: tuple[Node, ...]
    notes_visible: bool = False


INCIDENT = SeedDeck(
    name="bao-cao-su-co",
    notes_visible=True,
    slides=(
        SeedSlide(
            "Quy trình báo cáo sự cố",
            "Cần làm gì khi nghi ngờ thông tin của công ty bị lộ",
            "Bài này dành cho mọi nhân viên, không chỉ bộ phận kỹ thuật. Người phát hiện sự cố "
            "đầu tiên thường là người dùng bình thường.",
        ),
        SeedSlide(
            "Thế nào là một sự cố?",
            "Nhận được email hoặc tin nhắn đáng ngờ\n"
            "Lỡ bấm vào liên kết lạ hoặc nhập mật khẩu\n"
            "Mất máy tính, điện thoại hoặc thẻ ra vào\n"
            "Gửi nhầm tài liệu nội bộ ra ngoài",
            "Không cần chắc chắn mới báo. Báo nhầm mất vài phút, báo muộn có thể mất cả ngày.",
        ),
        SeedSlide(
            "Vì sao cần báo trong 15 phút?",
            "Báo sớm: Khóa tài khoản trước khi bị lợi dụng. Thu hồi email lừa đảo ở các máy khác.\n"
            "Báo muộn: Mật khẩu bị dùng ở hệ thống khác. Dữ liệu đã bị sao chép ra ngoài.",
        ),
        SeedSlide(
            "4 bước khi phát hiện email đáng ngờ",
            "1. Không bấm liên kết, không mở tệp đính kèm\n"
            "2. Chụp màn hình, giữ nguyên email trong hộp thư\n"
            "3. Bấm “Báo cáo lừa đảo” trong hộp thư hoặc gọi Phòng CNTT\n"
            "4. Chỉ xóa email sau khi Phòng CNTT xác nhận",
            "Không chuyển tiếp email đáng ngờ cho đồng nghiệp để hỏi: người nhận có thể bấm nhầm. "
            "Hãy gửi ảnh chụp màn hình.",
        ),
        SeedSlide(
            "Báo cáo cần có những gì?",
            "Bạn thấy gì và thấy lúc nào\n"
            "Bạn đã bấm, mở hoặc nhập những gì\n"
            "Thiết bị đang dùng và nơi bạn đang làm việc",
        ),
        SeedSlide(
            "Điều cần nhớ",
            "“Không ai bị kỷ luật vì báo một sự cố. Điều đáng ngại là im lặng.”",
        ),
    ),
    about=(
        p(
            "Bộ slide hướng dẫn các bước xử lý và báo cáo khi bạn nhận email đáng ngờ hoặc nghi "
            "ngờ đã làm lộ thông tin."
        ),
        h2("Sau bài học, bạn có thể"),
        ul(
            "Nhận ra những việc cần báo cáo.",
            "Thực hiện đúng 4 bước khi gặp email đáng ngờ.",
            "Báo cáo đủ thông tin để được hỗ trợ nhanh.",
        ),
    ),
)

# Other sample slide lessons. Its notes stay hidden, the default.
SAMPLE = SeedDeck(
    name="mau",
    slides=(
        SeedSlide("Bộ slide mẫu", "Dùng khi phát triển, nội dung thật do giảng viên tải lên"),
        SeedSlide(
            "Ba ý chính",
            "Hiểu khái niệm trước khi áp dụng\n"
            "Đối chiếu với công việc hằng ngày của bạn\n"
            "Ghi lại một việc sẽ làm khác đi từ ngày mai",
            "Ghi chú riêng của giảng viên: người học không được thấy dòng này.",
        ),
        SeedSlide("Kết thúc", "Xem tới trang cuối để được tính là hoàn thành"),
    ),
    about=(p("Bài slide mẫu dùng khi phát triển."),),
)

# By lesson title. Other slide lessons get SAMPLE.
DECKS = {"Quy trình báo cáo sự cố": INCIDENT}

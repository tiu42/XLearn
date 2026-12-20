"""The video of the sample video lessons, as if an instructor had uploaded it (UC-16).

dev_videos/mau.mp4 is 2 minutes of a still picture with a running clock, so that where the
player is can be seen at a glance. It was made with FFmpeg (fonts from Windows):

    ffmpeg -f lavfi -i "color=c=0x1F1D1B:s=960x540:r=15:d=120" -vf "drawbox=x=120:y=150:
      w=420:h=240:color=0x2A2F3A:t=fill,drawtext=fontfile='C\\:/Windows/Fonts/segoeui.ttf':
      text='%{eif\\:floor(t/60)\\:d\\:2}\\:%{eif\\:mod(floor(t),60)\\:d\\:2}':fontcolor=white:
      fontsize=72:x=600:y=230,..." -c:v libx264 -preset veryslow -crf 30 -pix_fmt yuv420p
      -movflags +faststart -an mau.mp4

``+faststart`` puts the index at the start of the file, so browsers play it before it has
all arrived.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from xlearn_core.dev_lesson_texts import Node, h2, p, ul
from xlearn_core.dev_quizzes import MULTI, SINGLE, SeedQuestion, tf

VIDEO_FILE = Path(__file__).parent / "dev_videos" / "mau.mp4"
VIDEO_DURATION_MS = 120_000

# What each video is about, by lesson title. Other video lessons get DEFAULT_ABOUT.
ABOUT: dict[str, tuple[Node, ...]] = {
    "Nhận diện email lừa đảo": (
        p(
            "Email lừa đảo thường giả danh đồng nghiệp, ngân hàng hoặc đối tác để lấy mật khẩu "
            "hay dụ bạn mở tệp độc hại. Bài này giúp bạn nhận ra các dấu hiệu phổ biến và biết "
            "cần làm gì khi nghi ngờ."
        ),
        h2("Sau bài học, bạn có thể"),
        ul(
            "Nhận ra 5 dấu hiệu thường gặp của email giả mạo",
            "Kiểm tra người gửi và liên kết trước khi bấm",
            "Báo cáo email đáng ngờ đúng quy trình của công ty",
        ),
    ),
}
DEFAULT_ABOUT: tuple[Node, ...] = (
    p("Video mẫu dùng khi phát triển. Xem ít nhất 90 % video để hoàn thành bài."),
)

# Lessons whose instructor lets learners skip ahead (UC-05 3a); the others do not.
SEEKABLE = {"Nguyên tắc viết ngắn gọn"}


@dataclass(frozen=True)
class SeedCheckpoint:
    """A question at a point of the video (UC-05), as an instructor would set it (UC-16 2b)."""

    at_ms: int
    question: SeedQuestion
    allow_skip: bool = True
    show_explanation: bool = True


# In-video questions by lesson title; other video lessons get DEFAULT_CHECKPOINTS.
CHECKPOINTS: dict[str, tuple[SeedCheckpoint, ...]] = {
    "Nhận diện email lừa đảo": (
        SeedCheckpoint(
            30_000,
            SeedQuestion(
                SINGLE,
                "Email dưới đây gửi từ “it-support@cornpany.vn”. Dấu hiệu đáng ngờ nhất là gì?",
                (
                    ("Tên hiển thị của người gửi là “Phòng IT”", False),
                    ("Tên miền “cornpany.vn” – chữ “m” bị thay bằng “rn”", True),
                    ("Email có chèn logo của công ty", False),
                    ("Email được gửi trong giờ hành chính", False),
                ),
                explanation="Tên miền thật của công ty là “company.vn”. Kẻ gian thay chữ “m” "
                "bằng “rn” để hai tên miền trông gần giống nhau. Luôn đọc kỹ từng ký tự của địa "
                "chỉ người gửi.",
            ),
        ),
        SeedCheckpoint(
            60_000,
            SeedQuestion(
                MULTI,
                "Những việc nào nên làm trước khi bấm vào một đường link trong email?",
                (
                    ("Rê chuột lên link để xem địa chỉ thật", True),
                    ("Kiểm tra địa chỉ email của người gửi", True),
                    ("Bấm thử rồi đóng tab ngay nếu thấy lạ", False),
                    ("Chuyển tiếp cho đồng nghiệp bấm thử", False),
                ),
                explanation="Rê chuột và kiểm tra người gửi không gây hại gì; chỉ cần mở trang giả "
                "là đã có thể bị đánh cắp phiên đăng nhập.",
            ),
            allow_skip=False,
        ),
        SeedCheckpoint(
            90_000,
            tf(
                "Khi nghi ngờ email lừa đảo, bạn nên xóa ngay để không ai bấm nhầm.",
                False,
                "Hãy báo phòng CNTT trước: họ cần email đó để chặn cho cả công ty.",
            ),
            show_explanation=False,
        ),
    ),
}
DEFAULT_CHECKPOINTS: tuple[SeedCheckpoint, ...] = (
    SeedCheckpoint(
        40_000,
        SeedQuestion(
            SINGLE,
            "Video mẫu này hiển thị gì?",
            (
                ("Đồng hồ chạy theo thời gian của video", True),
                ("Bài giảng có người thuyết trình", False),
                ("Slide có chữ", False),
            ),
            explanation="Video mẫu chỉ có một đồng hồ để dễ thấy đang phát tới đâu.",
        ),
    ),
    SeedCheckpoint(
        80_000,
        tf("Phải xem ít nhất 90 % video để hoàn thành bài.", True, "Đúng vậy (Q-07)."),
        allow_skip=False,
    ),
)

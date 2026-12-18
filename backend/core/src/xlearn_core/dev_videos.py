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

from pathlib import Path

from xlearn_core.dev_lesson_texts import Node, h2, p, ul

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

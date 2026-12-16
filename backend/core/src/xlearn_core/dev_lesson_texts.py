"""Bodies of the sample text lessons: ProseMirror JSON, as the editor of UC-16 will save."""

from __future__ import annotations

import re
from typing import Any

Node = dict[str, Any]

_INLINE = re.compile(r"\*\*(?P<bold>.+?)\*\*|`(?P<code>.+?)`|\[(?P<text>.+?)\]\((?P<href>.+?)\)")


def _inline(text: str) -> list[Node]:
    """**bold**, `code` and [text](href)."""
    nodes: list[Node] = []
    at = 0
    for m in _INLINE.finditer(text):
        if m.start() > at:
            nodes.append({"type": "text", "text": text[at : m.start()]})
        if m["bold"]:
            nodes.append({"type": "text", "text": m["bold"], "marks": [{"type": "bold"}]})
        elif m["code"]:
            nodes.append({"type": "text", "text": m["code"], "marks": [{"type": "code"}]})
        else:
            link = {"type": "link", "attrs": {"href": m["href"]}}
            nodes.append({"type": "text", "text": m["text"], "marks": [link]})
        at = m.end()
    if at < len(text):
        nodes.append({"type": "text", "text": text[at:]})
    return nodes


def p(text: str) -> Node:
    return {"type": "paragraph", "content": _inline(text)}


def h2(text: str) -> Node:
    return {"type": "heading", "attrs": {"level": 2}, "content": _inline(text)}


def h3(text: str) -> Node:
    return {"type": "heading", "attrs": {"level": 3}, "content": _inline(text)}


def _items(texts: tuple[str, ...]) -> list[Node]:
    return [{"type": "listItem", "content": [p(t)]} for t in texts]


def ul(*texts: str) -> Node:
    return {"type": "bulletList", "content": _items(texts)}


def ol(*texts: str) -> Node:
    return {"type": "orderedList", "content": _items(texts)}


def code(text: str) -> Node:
    return {"type": "codeBlock", "content": [{"type": "text", "text": text}]}


def callout(variant: str, *texts: str) -> Node:
    """variant: "example" or "note"."""
    return {"type": "callout", "attrs": {"variant": variant}, "content": [p(t) for t in texts]}


def table(header: tuple[str, ...], *rows: tuple[str, ...]) -> Node:
    def row(cell: str, texts: tuple[str, ...]) -> Node:
        return {"type": "tableRow", "content": [{"type": cell, "content": [p(t)]} for t in texts]}

    return {
        "type": "table",
        "content": [row("tableHeader", header), *(row("tableCell", r) for r in rows)],
    }


def document(blocks: tuple[Node, ...]) -> Node:
    """Numbers the top-level blocks: learners' citations and positions point at them."""
    content = [
        {**block, "attrs": {**block.get("attrs", {}), "id": f"b{i}"}}
        for i, block in enumerate(blocks, 1)
    ]
    return {"type": "doc", "content": content}


def plain_text(node: Node) -> str:
    if node["type"] == "text":
        return str(node["text"])
    inline = node["type"] in ("paragraph", "heading", "codeBlock")
    return ("" if inline else "\n").join(plain_text(child) for child in node.get("content", []))


# By lesson title. Other text lessons get DEFAULT_TEXT.
TEXTS: dict[str, tuple[Node, ...]] = {
    "Kiểm tra liên kết và tệp đính kèm": (
        p(
            "Phần lớn các vụ lừa đảo qua email đều cần bạn làm một trong hai việc: bấm vào một "
            "đường liên kết hoặc mở một tệp đính kèm. Chỉ cần dừng lại vài giây để kiểm tra, "
            "bạn đã chặn được gần hết rủi ro."
        ),
        h2("1. Rê chuột lên liên kết trước khi bấm"),
        p(
            "Văn bản hiển thị của liên kết có thể ghi bất cứ điều gì. Điều quan trọng là "
            "**địa chỉ thật hiện ra ở góc dưới trình duyệt khi bạn rê chuột lên**. Nếu tên miền "
            "chính không phải của công ty, đừng bấm."
        ),
        callout(
            "example",
            "Chữ hiển thị: **Cổng thông tin nội bộ – Đăng nhập**",
            "Địa chỉ thật: **portal-congty.vn.login-verify.example**",
            "Tên miền chính là “login-verify.example”, không phải tên miền của công ty.",
        ),
        p("Đọc tên miền từ phải sang trái, bắt đầu ngay trước dấu `/` đầu tiên:"),
        table(
            ("Địa chỉ", "Tên miền chính", "Có nên bấm?"),
            ("https://hr.congty.example/luong", "congty.example", "Có, đúng tên miền công ty"),
            ("https://congty.example.tk-ho-tro.example", "tk-ho-tro.example", "Không"),
            ("https://c0ngty.example/dang-nhap", "c0ngty.example", "Không, số 0 thay chữ o"),
        ),
        h3("Trên điện thoại"),
        p(
            "Không có chuột để rê, hãy nhấn giữ liên kết cho tới khi địa chỉ đầy đủ hiện ra, rồi "
            "bấm ra ngoài để đóng. Nếu địa chỉ bị cắt ngắn, chờ tới khi ngồi trước máy tính."
        ),
        h2("2. Cẩn trọng với tệp đính kèm"),
        ul(
            "Không mở tệp `.exe`, `.js` hay `.zip` có mật khẩu nếu bạn không chờ đợi chúng.",
            "Tệp Office yêu cầu “Enable Content” (bật macro) là dấu hiệu nguy hiểm.",
            "Khi nghi ngờ, gọi điện xác nhận với người gửi qua số điện thoại đã biết.",
        ),
        callout(
            "note",
            "Phòng CNTT không bao giờ yêu cầu bạn cung cấp mật khẩu qua email.",
        ),
        h2("3. Khi lỡ bấm vào liên kết lạ"),
        ol(
            "Ngắt máy khỏi mạng: tắt Wi-Fi và rút dây mạng.",
            "Không tắt máy, để bộ phận kỹ thuật còn kiểm tra được.",
            "Báo ngay cho Phòng CNTT và nói rõ bạn đã bấm gì, nhập gì.",
            "Đổi mật khẩu từ một thiết bị khác.",
        ),
        p("Báo sớm luôn tốt hơn giấu đi. Không ai bị kỷ luật vì báo một email đáng ngờ."),
    ),
    "Phân loại thông tin nội bộ": (
        p("Không phải thông tin nào cũng cần bảo vệ như nhau. Công ty dùng bốn mức phân loại."),
        table(
            ("Mức", "Ví dụ", "Được chia sẻ với"),
            ("Công khai", "Thông cáo báo chí", "Mọi người"),
            ("Nội bộ", "Sổ tay nhân viên", "Nhân viên công ty"),
            ("Hạn chế", "Hợp đồng khách hàng", "Người có liên quan"),
            ("Mật", "Bảng lương", "Người được chỉ định bằng tên"),
        ),
        h2("Khi chưa rõ mức"),
        p("Coi thông tin là **Hạn chế** cho tới khi hỏi được người tạo ra nó."),
    ),
    "Dùng thiết bị cá nhân an toàn": (
        p("Bạn được dùng điện thoại cá nhân cho công việc khi thiết bị đạt các điều kiện sau."),
        ul(
            "Khóa màn hình bằng mã từ 6 số trở lên hoặc sinh trắc học.",
            "Hệ điều hành còn được nhà sản xuất cập nhật.",
            "Không cài ứng dụng ngoài cửa hàng chính thức.",
        ),
        callout("note", "Mất thiết bị? Báo Phòng CNTT ngay để khóa phiên đăng nhập từ xa."),
    ),
    "Vì sao làm việc từ xa cần quy ước chung": (
        p(
            "Khi cả nhóm ngồi cùng phòng, rất nhiều thông tin được truyền đi mà không ai để ý: "
            "ai đang bận, việc nào gấp, quyết định nào vừa đổi. Làm việc từ xa làm mất kênh đó."
        ),
        h2("Ba việc dễ hỏng nhất"),
        ol(
            "Không biết đồng nghiệp có đang trực tuyến hay không.",
            "Quyết định nằm trong cuộc gọi, người vắng mặt không biết.",
            "Câu hỏi ngắn phải chờ nửa ngày mới có câu trả lời.",
        ),
        h2("Giờ chung"),
        p(
            "Cả nhóm cùng trực tuyến từ **9:30 đến 11:30** và từ **14:00 đến 16:00**. Ngoài hai "
            "khung này, mỗi người tự sắp xếp, miễn là lịch cá nhân luôn cập nhật."
        ),
        h2("Ghi lại quyết định"),
        p(
            "Quyết định nào ảnh hưởng tới hai người trở lên thì viết lại trong kênh của nhóm, "
            "ngay sau khi chốt. Một dòng là đủ:"
        ),
        code("[Quyết định] Lùi ngày bàn giao sang 20/12\nLý do: chờ dữ liệu từ khách hàng"),
        h2("Chọn kênh theo độ gấp"),
        table(
            ("Cần trả lời trong", "Dùng"),
            ("15 phút", "Gọi điện"),
            ("Vài giờ", "Tin nhắn"),
            ("Một ngày", "Email"),
        ),
        callout(
            "example",
            "Hỏng: “Em hỏi chút ạ?”",
            "Tốt: “Em cần số liệu tháng 11 trước 15:00 để gửi khách. Anh gửi giúp em nhé?”",
        ),
        p("Nói rõ việc cần, hạn cần và lý do. Người nhận trả lời được ngay, không phải hỏi lại."),
    ),
    "Một quy tắc để nhớ": (
        p("Nếu phải chọn một quy tắc duy nhất: **viết ra để người vắng mặt vẫn hiểu**."),
    ),
    "Tự rà soát trước khi bắt đầu": (
        p("Trước ngày làm việc từ xa đầu tiên, kiểm tra nhanh danh sách dưới đây."),
        ul(
            "Đã ghi giờ làm việc vào lịch chung.",
            "Đăng nhập được VPN và email trên máy mang về.",
            "Biết gọi ai khi máy gặp sự cố.",
        ),
    ),
}

DEFAULT_TEXT: tuple[Node, ...] = (
    p("Bài đọc mẫu dùng khi phát triển. Nội dung thật do giảng viên soạn."),
    h2("Ý chính"),
    ul(
        "Hiểu khái niệm trước khi áp dụng.",
        "Đối chiếu với công việc hằng ngày của bạn.",
        "Ghi lại một việc sẽ làm khác đi từ ngày mai.",
    ),
    callout("note", "Đọc hết bài để được tính là hoàn thành."),
)

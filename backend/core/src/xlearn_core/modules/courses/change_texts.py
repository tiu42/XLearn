"""What publishing would change, in words, for the notification of a request. The dialogs say it
with the same words: keep in step with frontend features/authoring/publishing/changes.ts."""

from __future__ import annotations

from xlearn_core.modules.courses.publish_changes import Change, ChangeKind

_FIELDS = {
    "title": "tên khóa",
    "code": "mã khóa",
    "short_description": "mô tả ngắn",
    "description": "mô tả chi tiết",
    "category_id": "danh mục",
    "level": "cấp độ",
    "estimated_minutes": "thời lượng",
    "completion_rule": "điều kiện hoàn thành",
    "final_exam_id": "kỳ thi cuối khóa",
    "cover_image_id": "ảnh bìa",
    "attachments": "tài liệu đính kèm",
    "is_required": "bắt buộc hay tùy chọn",
    "prerequisite_lesson_id": "bài điều kiện",
}


def change_text(change: Change) -> str:
    title = f"“{change.title}”"
    fields = ", ".join(_FIELDS.get(name, name) for name in change.fields)
    match change.kind:
        case ChangeKind.COURSE_INFO:
            return f"Sửa thông tin khóa: {fields}"
        case ChangeKind.MODULE_RENAMED:
            return f"Đổi tên chương “{change.previous_title}” thành {title}"
        case ChangeKind.MODULE_MOVED:
            return f"Đổi vị trí chương {title}"
        case ChangeKind.LESSON_ADDED:
            return f"Thêm bài {title} vào chương “{change.module_title}”"
        case ChangeKind.LESSON_REMOVED:
            opened = f" ({change.learner_count} người đã học)" if change.learner_count else ""
            return f"Xóa bài {title}{opened}"
        case ChangeKind.LESSON_RENAMED:
            return f"Đổi tên bài “{change.previous_title}” thành {title}"
        case ChangeKind.LESSON_MOVED if change.module_title:
            return (
                f"Chuyển bài {title} từ chương “{change.previous_module_title}” "
                f"sang “{change.module_title}”"
            )
        case ChangeKind.LESSON_MOVED:
            return f"Đổi vị trí bài {title}"
        case ChangeKind.LESSON_CONTENT:
            return f"Sửa nội dung bài {title}"
        case ChangeKind.LESSON_SETTINGS:
            return f"Sửa cài đặt bài {title}: {fields}"

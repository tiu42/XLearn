// Hằng số dùng chung của giao diện (thương hiệu, phòng ban, trạng thái khóa học), khớp backend/db/02_seed.sql.
// Mọi màn hình đã lấy dữ liệu thật từ API; file này không còn dữ liệu mẫu.
//
// Quy ước để lớp API chuyển đổi giữa DB và giao diện:
//   - Giá trị liệt kê dùng đúng tên trong DB: courses.status = draft | published | archived,
//     lessons.lesson_type = video | pdf | page | quiz, quiz_questions.question_type =
//     single_choice | multiple_choice | true_false | short_text, quizzes.review_policy =
//     after_submit | after_close | never.
//   - Thời gian quiz: giao diện dùng PHÚT, DB lưu GIÂY (time_limit_seconds). NULL = không giới hạn.
//   - Số lượt làm: giao diện dùng 0 = không giới hạn, DB dùng NULL (CHECK max_attempts > 0).
//   - Ngày: giao diện dùng 'YYYY-MM-DD' giờ Việt Nam, DB lưu TIMESTAMPTZ (UTC) cuối ngày 23:59:59+07.
//   - Ảnh trong bài đọc: Markdown tham chiếu ![mô tả](file:<storage_object_id>); API trả URL tạm thời của từng ảnh.

export const BRAND = { name: 'Học viện XLearn', logo: 'X' }

/* --------------------------------------------------------------------------
 * Phòng ban (bảng departments)
 * ------------------------------------------------------------------------ */
export const DEPARTMENTS = [
    { code: 'HSE', name: 'An toàn - Sức khỏe - Môi trường', short: 'HSE' },
    { code: 'VH', name: 'Vận hành', short: 'Vận hành' },
    { code: 'CNTT', name: 'Công nghệ thông tin', short: 'CNTT' },
    { code: 'KH', name: 'Kế hoạch', short: 'Kế hoạch' },
    { code: 'NS', name: 'Nhân sự', short: 'Nhân sự' },
]
export const deptShort = (code) => DEPARTMENTS.find((d) => d.code === code)?.short ?? code

export const COURSE_STATUS = {
    published: { label: 'Đang mở', tone: 'green' },
    draft: { label: 'Bản nháp', tone: 'gray' },
    archived: { label: 'Lưu trữ', tone: 'orange' },
}

/* Tiện ích định dạng */
export const fmtDate = (iso) => {
    if (!iso) return '—'
    const [y, m, d] = iso.slice(0, 10).split('-')
    return `${d}/${m}/${y}`
}

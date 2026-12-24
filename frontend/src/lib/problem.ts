/** RFC 9457 errors from the API (8.3). The UI picks its text from `code`, never `detail`. */

export type FieldError = { field: string; code: string; message?: string }

export type Problem = {
  type: string
  title: string
  status: number
  code: string
  traceId: string
  detail?: string
  errors?: FieldError[]
  /** PREREQUISITE_ORDER: the lesson placed too early, and the one it needs. */
  lessonTitle?: string
  prerequisiteTitle?: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly problem: Problem | null
  /** Seconds, from the Retry-After header (429). */
  readonly retryAfter: number | null

  constructor(status: number, problem: Problem | null, retryAfter: number | null = null) {
    super(problem?.title ?? `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.code = problem?.code ?? (status >= 500 ? 'INTERNAL_ERROR' : 'HTTP_ERROR')
    this.problem = problem
    this.retryAfter = retryAfter
  }

  fieldErrors(field: string): FieldError[] {
    return this.problem?.errors?.filter((e) => e.field === field) ?? []
  }
}

/**
 * Build an ApiError from an openapi-fetch result: `body` is its already-parsed `error`
 * (the response body can only be read once, and openapi-fetch has read it).
 */
export function toApiError(response: Response, body: unknown): ApiError {
  const problem =
    body && typeof body === 'object' && 'code' in body ? (body as Problem) : null
  const retry = Number(response.headers.get('Retry-After'))
  return new ApiError(response.status, problem, Number.isFinite(retry) && retry > 0 ? retry : null)
}

const MESSAGES: Record<string, string> = {
  INVALID_CREDENTIALS: 'Email hoặc mật khẩu không đúng.',
  ACCOUNT_DISABLED:
    'Tài khoản đã bị vô hiệu hóa. Liên hệ quản trị viên nếu bạn cho rằng đây là nhầm lẫn.',
  UNAUTHENTICATED: 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.',
  FORBIDDEN: 'Bạn không có quyền thực hiện thao tác này.',
  CERTIFICATE_REVOKED: 'Chứng chỉ đã bị thu hồi.',
  EXPIRY_IN_PAST: 'Ngày hết hạn phải từ hôm nay trở đi.',
  WRONG_CURRENT_PASSWORD: 'Mật khẩu hiện tại không đúng.',
  WEAK_PASSWORD: 'Mật khẩu mới chưa đạt yêu cầu.',
  VALIDATION_FAILED: 'Dữ liệu chưa hợp lệ, vui lòng kiểm tra lại.',
  ENROLLMENT_REMOVED:
    'Bạn đã bị gỡ khỏi khóa này. Liên hệ giảng viên phụ trách để được thêm lại.',
  NOT_ENROLLED: 'Bạn cần tham gia khóa học để mở bài này.',
  PREREQUISITE_REQUIRED: 'Bạn cần học xong bài điều kiện trước khi mở bài này.',
  SELF_ENROLL_NOT_ALLOWED: 'Khóa học này không còn mở tự đăng ký cho bạn.',
  QUIZ_NOT_OPEN: 'Quiz chưa mở hoặc đã đóng.',
  NO_ATTEMPTS_LEFT: 'Bạn đã dùng hết số lượt làm bài quiz này.',
  NOT_ENOUGH_QUESTIONS: 'Bài quiz chưa đủ câu hỏi. Liên hệ giảng viên phụ trách.',
  ATTEMPT_CLOSED: 'Lượt làm đã kết thúc, không sửa được câu trả lời nữa.',
  ATTEMPT_IN_PROGRESS: 'Lượt làm chưa nộp nên chưa xem lại được.',
  CHECKPOINT_NOT_REACHED:
    'Chưa lưu được tiến độ xem video nên chưa mở được câu hỏi. Thử lại sau giây lát.',
  CHECKPOINT_NOT_SKIPPABLE: 'Câu hỏi này không thể bỏ qua.',
  PRECONDITION_FAILED:
    'Khóa học vừa được sửa ở nơi khác nên chưa lưu được. Tải bản mới nhất rồi sửa lại.',
  COURSE_CODE_TAKEN: 'Mã khóa này đã được dùng cho khóa khác.',
  COURSE_IN_USE: 'Khóa đã có người học hoặc kỳ thi nên không xóa được. Hãy lưu trữ khóa.',
  COURSE_NOT_PUBLISHED: 'Khóa chưa xuất bản nên không lưu trữ hay khôi phục được.',
  COURSE_ARCHIVED: 'Khóa đang lưu trữ. Khôi phục khóa trước khi xuất bản.',
  NOT_COURSE_OWNER: 'Chỉ người phụ trách chính hoặc quản trị viên đổi được giảng viên của khóa.',
  ASSIGN_NOT_PUBLISHED: 'Khóa cần ở trạng thái Đã xuất bản để chỉ định người học.',
  DUE_DATE_NOT_ALLOWED: 'Chỉ đổi được hạn của người được chỉ định và đang học.',
  LEARNER_ALREADY_REMOVED: 'Người học này đã được gỡ khỏi khóa trước đó.',
  COVER_TOO_LARGE: 'Ảnh bìa tối đa 5 MB.',
  COVER_TOO_SMALL: 'Ảnh bìa cần tối thiểu 1280×720.',
  COVER_UNREADABLE: 'Không đọc được ảnh này. Chọn ảnh JPEG, PNG hoặc WebP khác.',
  FILE_TOO_LARGE: 'Video tối đa 4 GB.',
  UNSUPPORTED_MEDIA_TYPE: 'Chọn video MP4, MOV, WebM hoặc MKV.',
  UPLOAD_CLOSED: 'Lần tải lên này đã kết thúc. Hãy tải video lên lại.',
  UPLOAD_INCOMPLETE: 'Tệp chưa được tải lên đủ. Hãy tải video lên lại.',
  VIDEO_NOT_READY: 'Video chưa xử lý xong nên chưa lưu được các mốc câu hỏi.',
  CHECKPOINT_TOO_CLOSE: 'Hai mốc câu hỏi phải cách nhau ít nhất 10 giây.',
  CHECKPOINT_OUT_OF_RANGE: 'Có mốc câu hỏi nằm ngoài độ dài video. Dời hoặc xóa mốc đó.',
  QUESTION_ALREADY_USED: 'Một câu hỏi chỉ gắn được vào một mốc của video.',
  QUESTION_NOT_ELIGIBLE: 'Có câu hỏi vừa ngưng dùng. Chọn câu khác cho mốc đó.',
  TOPIC_NAME_TAKEN: 'Ngân hàng đã có topic tên này.',
  TOPIC_IN_USE: 'Topic đang được câu hỏi, quiz hoặc kỳ thi dùng nên chưa xóa được.',
  QUESTION_INCOMPLETE: 'Câu hỏi còn thiếu đáp án nên chưa duyệt được. Sửa nội dung trước.',
  QUIZ_HAS_ATTEMPTS: 'Quiz vừa có người làm nên không đổi câu hỏi được nữa. Tải lại trang rồi sửa thiết lập.',
  MEDIA_IN_USE: 'Tệp này đã dùng cho một bài khác. Hãy tải lên lại.',
  EXAM_HAS_ATTEMPTS:
    'Kỳ thi đã có người làm nên chỉ sửa được giờ mở, giờ đóng, cách công bố và xem lại.',
  EXAM_NOT_READY: 'Kỳ thi chưa đủ điều kiện: kiểm tra câu hỏi, thí sinh và thời gian.',
  EXAM_ARCHIVED: 'Kỳ thi đang lưu trữ. Khôi phục kỳ thi trước khi sửa.',
  EXAM_IN_USE: 'Kỳ thi đã xuất bản, có người làm hoặc đang là kỳ thi cuối khóa.',
  EXAM_NOT_PUBLISHED: 'Kỳ thi chưa xuất bản hoặc đã lưu trữ.',
  EXAM_NOT_DRAFT: 'Kỳ thi đã được xuất bản trước đó.',
  EXAM_NOT_ARCHIVED: 'Kỳ thi không ở trạng thái lưu trữ.',
  EXAM_ALREADY_OPEN: 'Kỳ thi đang mở.',
  EXAM_NOT_OPEN: 'Kỳ thi chưa mở hoặc đã đóng.',
  RESULTS_PUBLISHED: 'Điểm đã công bố và có người nộp bài nên không quay lại được.',
  PENDING_GRADING: 'Còn bài chờ chấm. Chấm hết rồi mới công bố điểm được.',
  QUESTION_NOT_USABLE: 'Có câu hỏi không còn được duyệt cho kỳ thi. Bỏ hoặc thay câu khác.',
  SEB_FILE_INVALID: 'Tệp này không phải cấu hình Safe Exam Browser hợp lệ.',
  SEB_FILE_ENCRYPTED:
    'Tệp .seb có mật khẩu nên không tính được Config Key. Lưu lại tệp không đặt mật khẩu.',
  SEB_KEYS_NOT_SENT:
    'Cấu hình đang tắt “Use Browser & Config Keys”. Bật lên trong SEB Config Tool rồi lưu lại.',
  SEB_FILE_TOO_LARGE: 'Tệp .seb tối đa 1 MB.',
  EMAIL_TAKEN: 'Email này đã có tài khoản.',
  EMPLOYEE_CODE_TAKEN: 'Mã nhân viên đã thuộc tài khoản khác.',
  UNKNOWN_DEPARTMENT: 'Phòng ban không tồn tại hoặc đã ngưng dùng.',
  UNKNOWN_JOB_TITLE: 'Chức danh không tồn tại hoặc đã ngưng dùng.',
  LAST_ADMIN: 'Hệ thống cần ít nhất một Admin đang hoạt động: không thể gỡ Admin cuối cùng.',
  DEPARTMENT_CODE_TAKEN: 'Mã phòng ban đã được dùng.',
  DEPARTMENT_CYCLE: 'Không thể đặt phòng ban dưới chính nó hoặc phòng ban con của nó.',
  DEPARTMENT_IN_USE:
    'Phòng ban còn người dùng hoặc phòng ban con đang dùng. Chuyển họ sang nơi khác trước khi ngưng dùng.',
  JOB_TITLE_CODE_TAKEN: 'Mã chức danh đã được dùng.',
  JOB_TITLE_IN_USE: 'Chức danh còn người dùng. Đổi chức danh của họ trước khi ngưng dùng.',
  IMAGE_UNREADABLE: 'Không đọc được ảnh. Dùng tệp PNG, JPEG hoặc WebP.',
  IMAGE_TOO_LARGE: 'Ảnh vượt quá dung lượng cho phép.',
  UNKNOWN_IMAGE: 'Ảnh không còn tồn tại. Tải ảnh lên lại.',
  GROUP_NAME_TAKEN: 'Đã có nhóm tên này.',
  GROUP_CRITERIA_EMPTY: 'Nhóm động cần ít nhất một phòng ban hoặc chức danh.',
  GROUP_IN_USE: 'Nhóm đang được dùng để chỉ định khóa học hoặc gán thí sinh. Gỡ nhóm khỏi các nơi này trước khi xóa.',
  GROUP_NOT_STATIC: 'Thành viên của nhóm động tính theo tiêu chí.',
  GROUP_NOT_DYNAMIC: 'Nhóm tĩnh không có tiêu chí.',
  CANNOT_DISABLE_SELF: 'Bạn không thể tự vô hiệu hóa tài khoản của mình.',
  NETWORK_ERROR: 'Không kết nối được máy chủ. Kiểm tra mạng và thử lại.',
}

/** Vietnamese text for an error, by code. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'LOGIN_LOCKED') {
      const minutes = Math.max(1, Math.ceil((error.retryAfter ?? 900) / 60))
      return `Tài khoản tạm khóa do đăng nhập sai 5 lần. Thử lại sau ${minutes} phút hoặc liên hệ quản trị viên.`
    }
    if (error.code === 'PREREQUISITE_ORDER' && error.problem) {
      const { lessonTitle, prerequisiteTitle } = error.problem
      return `“${lessonTitle}” phải đứng sau bài điều kiện của nó là “${prerequisiteTitle}”.`
    }
    return MESSAGES[error.code] ?? 'Đã có lỗi xảy ra. Vui lòng thử lại.'
  }
  if (error instanceof TypeError) return MESSAGES.NETWORK_ERROR
  return 'Đã có lỗi xảy ra. Vui lòng thử lại.'
}

/** Messages for password rule failures (errors[].code from WEAK_PASSWORD). */
export const PASSWORD_RULE_MESSAGES: Record<string, string> = {
  TOO_SHORT: 'Mật khẩu cần ít nhất 12 ký tự.',
  TOO_LONG: 'Mật khẩu tối đa 128 ký tự.',
  CONTAINS_EMAIL: 'Mật khẩu không được chứa email của bạn.',
  CONTAINS_PRODUCT_NAME: 'Mật khẩu không được chứa tên hệ thống.',
  TOO_COMMON: 'Mật khẩu quá phổ biến, dễ đoán.',
  TOO_SIMPLE: 'Mật khẩu quá đơn giản (lặp ký tự hoặc dãy phím liền nhau).',
  SAME_AS_CURRENT: 'Mật khẩu mới phải khác mật khẩu hiện tại.',
}

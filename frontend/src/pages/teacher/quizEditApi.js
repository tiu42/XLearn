import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import api from '../../api'
import { MY_COURSES_KEY } from '../learner/myCoursesApi'
import { contentKey } from './contentApi'
import { TEACH_COURSES_KEY } from './teachApi'

/**
 * Soạn bài kiểm tra: GET/PUT /teach/courses/:id/quizzes/:lessonId (key ['teach-quiz', courseId, lessonId]).
 * PUT gửi toàn bộ bài (tên, cài đặt, câu hỏi theo thứ tự); câu / phương án giữ id thì được sửa, thiếu thì bị xóa.
 * Xóa bài kiểm tra = xóa bài học (DELETE /teach/courses/:id/lessons/:lessonId).
 *
 * Chuyển đổi giao diện ↔ API (xem quy ước ở đầu data/mock.js): thời gian phút ↔ giây, trống = không giới hạn;
 * số lượt 0 ↔ null; giờ mở/đóng 'YYYY-MM-DDTHH:mm' giờ Việt Nam ↔ thời điểm ISO.
 */
export const quizKey = (courseId, lessonId) => ['teach-quiz', String(courseId), String(lessonId)]

export const useTeachQuiz = (courseId, lessonId) => useQuery({
    queryKey: quizKey(courseId, lessonId),
    queryFn: ({ signal }) => api.get(`/teach/courses/${courseId}/quizzes/${lessonId}`, { signal }).then((r) => r.data),
    staleTime: Infinity, // đang soạn thì không tự tải lại đè lên bản nháp
})

function useInvalidate(courseId) {
    const qc = useQueryClient()
    return () => Promise.all([
        qc.invalidateQueries({ queryKey: contentKey(courseId) }),
        qc.invalidateQueries({ queryKey: TEACH_COURSES_KEY }),
        qc.invalidateQueries({ queryKey: MY_COURSES_KEY }),
    ])
}

export function useSaveQuiz(courseId, lessonId) {
    const qc = useQueryClient()
    const invalidate = useInvalidate(courseId)
    return useMutation({
        mutationFn: (body) => api.put(`/teach/courses/${courseId}/quizzes/${lessonId}`, body).then((r) => r.data),
        onSuccess: (data) => {
            qc.setQueryData(quizKey(courseId, lessonId), data)
            return invalidate()
        },
    })
}

/** Xóa xong, màn soạn tự rời trang rồi bỏ cache của bài (bỏ trước thì màn đang mở sẽ tải lại và báo 404). */
export function useDeleteQuiz(courseId, lessonId) {
    const invalidate = useInvalidate(courseId)
    return useMutation({
        mutationFn: () => api.delete(`/teach/courses/${courseId}/lessons/${lessonId}`),
        onSuccess: invalidate,
    })
}

/* Giờ mở/đóng: ô datetime-local hiện giờ Việt Nam */
const TZ = 'Asia/Ho_Chi_Minh'
const toLocalInput = (iso) => (iso
    ? new Date(iso).toLocaleString('sv-SE', { timeZone: TZ }).replace(' ', 'T').slice(0, 16) // sv-SE → YYYY-MM-DD HH:mm:ss
    : '')
const toIso = (value) => (value ? `${value}:00+07:00` : null)

let seq = 0
const newKey = () => `new-${++seq}`

/** Câu hỏi mới theo dạng. key: khóa React (câu đã lưu dùng id). */
export function newQuestion(t) {
    const base = { key: newKey(), id: null, t, pts: 1, q: '', e: '', answered: false }
    if (t === 'short_text') return { ...base, o: [], c: [], accept: [{ id: null, text: '' }] }
    const o = t === 'true_false' ? ['Đúng', 'Sai'] : ['', '', '', '']
    return { ...base, o: o.map((text) => ({ id: null, text })), c: [], accept: [] }
}

/** API → bản nháp của màn soạn. Câu hỏi: t dạng câu, pts điểm, q đề, e giải thích,
 * o phương án [{id, text}], c chỉ số các đáp án đúng, accept đáp án chấp nhận (tự luận ngắn). */
export const toDraft = (x) => ({
    title: x.title,
    is_graded: x.is_graded,
    settings: {
        minutes: x.time_limit_seconds ? Math.round(x.time_limit_seconds / 60) : '',
        attempts: x.max_attempts ?? 0,
        pass: x.pass_score_percent,
        opens_at: toLocalInput(x.opens_at),
        closes_at: toLocalInput(x.closes_at),
        review_policy: x.review_policy,
        shuffle_questions: x.shuffle_questions,
    },
    questions: x.questions.map((q) => {
        const opts = q.options.map((o) => ({ id: o.id, text: o.content }))
        const base = { key: String(q.id), id: q.id, t: q.question_type, pts: q.points, q: q.content, e: q.explanation ?? '', answered: q.answered }
        return q.question_type === 'short_text'
            ? { ...base, o: [], c: [], accept: opts }
            : { ...base, o: opts, c: q.options.flatMap((o, i) => (o.is_correct ? [i] : [])), accept: [] }
    }),
})

/** Bản nháp → body PUT. */
export const toBody = (d) => ({
    title: d.title.trim(),
    is_graded: d.is_graded,
    pass_score_percent: Number(d.settings.pass),
    time_limit_seconds: Number(d.settings.minutes) > 0 ? Math.round(Number(d.settings.minutes) * 60) : null,
    max_attempts: Number(d.settings.attempts) > 0 ? Number(d.settings.attempts) : null,
    shuffle_questions: d.settings.shuffle_questions,
    opens_at: toIso(d.settings.opens_at),
    closes_at: toIso(d.settings.closes_at),
    review_policy: d.settings.review_policy,
    questions: d.questions.map((q) => ({
        id: q.id,
        question_type: q.t,
        content: q.q.trim(),
        explanation: q.e.trim() || null,
        points: Number(q.pts) || 0,
        options: q.t === 'short_text'
            ? q.accept.map((a) => ({ id: a.id, content: a.text.trim(), is_correct: true }))
            : q.o.map((o, i) => ({ id: o.id, content: o.text.trim(), is_correct: q.c.includes(i) })),
    })),
})

/** Lỗi chặn lưu đầu tiên: { index, message } (index = -1: lỗi ở phần cài đặt); null = lưu được.
 * Câu chưa chọn đáp án đúng không chặn lưu (soạn dở), chỉ cảnh báo. */
export function firstError(d) {
    const s = d.settings
    if (!d.title.trim()) return { index: -1, message: 'Vui lòng nhập tên bài kiểm tra.' }
    if (s.minutes !== '' && !(Number(s.minutes) >= 1)) return { index: -1, message: 'Thời gian làm bài tối thiểu 1 phút.' }
    if (!(Number(s.attempts) >= 0)) return { index: -1, message: 'Số lượt làm không hợp lệ.' }
    // ck_quizzes_window: giờ đóng phải sau giờ mở
    if (s.opens_at && s.closes_at && s.closes_at <= s.opens_at) return { index: -1, message: 'Chưa lưu: giờ đóng phải sau giờ mở.' }
    for (const [i, q] of d.questions.entries()) {
        const n = i + 1
        if (!q.q.trim()) return { index: i, message: `Câu ${n}: chưa nhập nội dung câu hỏi.` }
        if (q.t === 'short_text') {
            if (!q.accept.length || q.accept.some((a) => !a.text.trim())) return { index: i, message: `Câu ${n}: còn đáp án chấp nhận để trống.` }
        } else if (q.o.some((o) => !o.text.trim())) {
            return { index: i, message: `Câu ${n}: còn phương án để trống.` }
        }
    }
    return null
}

export const missingAnswer = (q) => q.t !== 'short_text' && !q.c.length

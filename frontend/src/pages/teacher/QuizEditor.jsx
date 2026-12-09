import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { errorMessage } from '../../api'
import { ConfirmDialog } from '../../components/ui'
import { useToast } from '../../components/hooks'
import { LETTERS } from '../learner/quiz'
import { CourseLoadState } from './CourseHead'
import { firstError, missingAnswer, newQuestion, quizKey, toBody, toDraft, useDeleteQuiz, useSaveQuiz, useTeachQuiz } from './quizEditApi'
import { useTeachCourse } from './teachApi'
import './teacher.css'

const TL = { single_choice: 'MỘT ĐÁP ÁN', multiple_choice: 'NHIỀU ĐÁP ÁN', true_false: 'ĐÚNG / SAI', short_text: 'TỰ LUẬN NGẮN' }
const TC = { single_choice: 'tag-page', multiple_choice: 'tag-video', true_false: 'tag-exam', short_text: 'tag-text' }
const REVIEW = [['after_submit', 'Ngay sau khi nộp bài'], ['after_close', 'Sau khi bài đóng'], ['never', 'Không hiển thị']]
const MAX_OPTIONS = 6
const swap = (a, i, j) => { const b = [...a];[b[i], b[j]] = [b[j], b[i]]; return b }

export default function QuizEditor() {
    const { courseId, quizId } = useParams()
    const course = useTeachCourse(courseId)
    const quiz = useTeachQuiz(courseId, quizId)

    if (course.isPending || course.error) return <CourseLoadState error={course.error} />
    if (quiz.isPending) return <CourseLoadState />
    if (quiz.error) {
        const code = quiz.error.response?.status
        return (
            <main className="container container--1280 container--teach">
                <Link to={`/teach/courses/${courseId}/content`} className="back-link">‹ Về nội dung khóa</Link>
                <div role="alert" className="status-msg status-msg--error">
                    {code === 404 || code === 422 ? 'Không tìm thấy bài kiểm tra (có thể đã bị xóa).' : errorMessage(quiz.error, 'Không tải được bài kiểm tra.')}
                </div>
            </main>
        )
    }
    // key: đổi bài kiểm tra thì soạn lại từ đầu
    return <Editor key={quizId} courseId={courseId} quizId={quizId} course={course.data} quiz={quiz.data} />
}

function Editor({ courseId, quizId, course, quiz }) {
    const navigate = useNavigate()
    const qc = useQueryClient()
    const [draft, setDraft] = useState(() => toDraft(quiz))
    const [dirty, setDirty] = useState(false)
    const [openKey, setOpenKey] = useState(() => draft.questions[0]?.key ?? null)
    const [confirm, setConfirm] = useState(null)
    const [error, setError] = useState('')
    const [toast, flash] = useToast()
    const save = useSaveQuiz(courseId, quizId)
    const remove = useDeleteQuiz(courseId, quizId)
    const ro = !quiz.can_edit

    // Rời trang (đóng tab, tải lại) khi còn thay đổi chưa lưu → trình duyệt hỏi lại
    useEffect(() => {
        if (!dirty) return
        const warn = (e) => { e.preventDefault(); e.returnValue = '' }
        window.addEventListener('beforeunload', warn)
        return () => window.removeEventListener('beforeunload', warn)
    }, [dirty])

    const { questions: qs, settings: set } = draft
    const edit = (fn) => { setDraft(fn); setDirty(true); setError('') }
    const setQs = (fn) => edit((d) => ({ ...d, questions: fn(d.questions) }))
    const setSet = (fn) => edit((d) => ({ ...d, settings: fn(d.settings) }))
    const upd = (key, fn) => setQs((list) => list.map((q) => (q.key === key ? fn({ ...q }) : q)))
    const setS = (k) => (e) => { const v = e.target.value; setSet((s) => ({ ...s, [k]: v })) }
    const total = qs.reduce((sum, q) => sum + (Number(q.pts) || 0), 0)
    const cnt = (t) => qs.filter((q) => q.t === t).length

    const add = (t) => {
        const q = newQuestion(t)
        setQs((list) => [...list, q])
        setOpenKey(q.key)
    }

    const onSave = () => {
        const bad = firstError(draft)
        if (bad) {
            if (bad.index >= 0) setOpenKey(qs[bad.index].key)
            setError(bad.message)
            return
        }
        // Câu mới chưa có id: sau khi lưu mở lại câu ở cùng vị trí
        const openIndex = qs.findIndex((q) => q.key === openKey)
        save.mutate(toBody(draft), {
            onSuccess: (saved) => {
                const next = toDraft(saved)
                setDraft(next)
                setDirty(false)
                setOpenKey(openIndex >= 0 ? next.questions[openIndex]?.key ?? null : null)
                const missing = next.questions.filter(missingAnswer).length
                flash(missing ? `Đã lưu. Còn ${missing} câu chưa chọn đáp án đúng.` : 'Đã lưu bài kiểm tra.')
            },
            onError: (err) => setError(errorMessage(err, 'Không lưu được bài kiểm tra.')),
        })
    }

    const onConfirm = () => {
        if (confirm.kind === 'test') {
            remove.mutate(undefined, {
                onSuccess: () => {
                    setDirty(false)
                    navigate(`/teach/courses/${courseId}/content`, { replace: true })
                    qc.removeQueries({ queryKey: quizKey(courseId, quizId) })
                },
                onError: (err) => { setConfirm(null); setError(errorMessage(err, 'Không xóa được bài kiểm tra.')) },
            })
            return
        }
        setQs((l) => l.filter((q) => q.key !== confirm.key))
        flash('Đã xóa câu hỏi. Nhấn “Lưu” để lưu thay đổi.')
        setConfirm(null)
    }

    const confirmQIndex = confirm?.kind === 'q' ? qs.findIndex((q) => q.key === confirm.key) + 1 : 0
    const contentUrl = `/teach/courses/${courseId}/content`

    return (
        <>
            <div className="course-head">
                <div className="course-head__inner course-head__inner--pad">
                    <nav aria-label="Đường dẫn" className="breadcrumb">
                        <Link to="/teach">Khóa học</Link><span aria-hidden="true">›</span>
                        <Link to={contentUrl}>{course.title}</Link><span aria-hidden="true">›</span><span>Bài kiểm tra</span>
                    </nav>
                    <div className="row-between" style={{ alignItems: 'flex-end' }}>
                        <div className="field" style={{ flex: '1 1 420px' }}>
                            <label htmlFor="qt" style={{ fontSize: 13, color: 'var(--text-2)' }}>Tên bài kiểm tra</label>
                            <input id="qt" className="input" style={{ minHeight: 46, maxWidth: 620, fontSize: 20, fontWeight: 700 }} maxLength={255} readOnly={ro}
                                value={draft.title} onChange={(e) => { const v = e.target.value; edit((d) => ({ ...d, title: v })) }} />
                        </div>
                        <div className="row" style={{ gap: 8 }}>
                            {dirty && <span className="small text-2">Có thay đổi chưa lưu</span>}
                            <Link to={contentUrl} className="btn">‹ Về nội dung khóa</Link>
                            {!ro && <>
                                <button type="button" className="btn btn--danger-ghost" onClick={() => setConfirm({ kind: 'test' })} disabled={remove.isPending}>Xóa bài kiểm tra</button>
                                <button type="button" className="btn btn--primary" onClick={onSave} disabled={save.isPending}>{save.isPending ? 'Đang lưu…' : 'Lưu'}</button>
                            </>}
                        </div>
                    </div>
                    {ro && <div className="status-msg" style={{ background: 'var(--bg-subtle)' }}>Bạn là trợ giảng của khóa này nên chỉ xem được bài kiểm tra.</div>}
                    {quiz.attempt_count > 0 && !ro && (
                        <div className="status-msg" style={{ background: 'var(--bg-subtle)', lineHeight: 1.5 }}>
                            Đã có {quiz.attempt_count} lượt làm bài. Sửa đáp án đúng hoặc điểm không chấm lại các lượt đã nộp;
                            câu đã có học viên trả lời không xóa hoặc đổi dạng được.
                        </div>
                    )}
                    {error && <div role="alert" className="status-msg status-msg--error">{error}</div>}
                </div>
            </div>

            <div className="qe-layout">
                <main style={{ flex: '999 1 560px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
                    <div className="row-between" style={{ gap: 10 }}>
                        <h2 style={{ fontSize: 18, fontWeight: 700 }}>Câu hỏi · {qs.length} câu · {total} điểm</h2>
                        <span className="small text-2">{cnt('single_choice')} một đáp án · {cnt('multiple_choice')} nhiều đáp án · {cnt('true_false')} đúng/sai · {cnt('short_text')} tự luận ngắn</span>
                    </div>

                    {!qs.length && (
                        <div className="center-state" style={{ minHeight: 120 }}>
                            {ro ? 'Bài kiểm tra chưa có câu hỏi.' : 'Chưa có câu hỏi. Thêm câu hỏi bằng các nút bên dưới; học viên chỉ làm được bài khi có ít nhất một câu.'}
                        </div>
                    )}

                    {qs.map((q, i) => (
                        <QuestionCard key={q.key} q={q} i={i} n={qs.length} ro={ro} open={openKey === q.key}
                            onToggle={() => setOpenKey(openKey === q.key ? null : q.key)}
                            onMove={(a, b) => setQs((l) => swap(l, a, b))}
                            onDelete={() => setConfirm({ kind: 'q', key: q.key })}
                            upd={(fn) => upd(q.key, fn)} />
                    ))}

                    {!ro && (
                        <div className="add-q">
                            <span style={{ fontSize: 14, fontWeight: 700, color: 'var(--primary-dark)', marginRight: 6 }}>+ Thêm câu hỏi:</span>
                            <button type="button" className="btn btn--soft" style={{ minHeight: 38 }} onClick={() => add('single_choice')}>Một đáp án</button>
                            <button type="button" className="btn btn--soft" style={{ minHeight: 38 }} onClick={() => add('multiple_choice')}>Nhiều đáp án</button>
                            <button type="button" className="btn btn--soft" style={{ minHeight: 38 }} onClick={() => add('true_false')}>Đúng / Sai</button>
                            <button type="button" className="btn btn--soft" style={{ minHeight: 38 }} onClick={() => add('short_text')}>Tự luận ngắn</button>
                        </div>
                    )}
                </main>

                <aside aria-labelledby="sh" className="qe-side">
                    <h2 id="sh" style={{ fontSize: 17, fontWeight: 700 }}>Cài đặt</h2>
                    <fieldset className="qe-fields" disabled={ro}>
                        <div className="stack">
                            <span id="kl" style={{ fontSize: 14, fontWeight: 600 }}>Loại</span>
                            <div role="radiogroup" aria-labelledby="kl" className="seg" style={{ borderRadius: 6, background: '#F1F3F5' }}>
                                <button type="button" role="radio" aria-checked={!draft.is_graded} onClick={() => edit((d) => ({ ...d, is_graded: false }))}>Quiz luyện tập</button>
                                <button type="button" role="radio" aria-checked={draft.is_graded}
                                    onClick={() => edit((d) => (d.is_graded ? d : { ...d, is_graded: true, settings: { ...d.settings, attempts: 1, review_policy: 'after_close' } }))}>Tính điểm</button>
                            </div>
                            <span className="small text-2" style={{ lineHeight: 1.5 }}>
                                {draft.is_graded ? 'Tính vào kết quả khóa học và là điều kiện hoàn thành khóa.' : 'Giúp học viên tự ôn sau bài học, không tính vào kết quả khóa học.'}
                            </span>
                        </div>
                        <div className="field-row" style={{ gap: 12 }}>
                            <div className="field field--narrow"><label htmlFor="s-t">Thời gian (phút)</label><input id="s-t" type="number" min="1" className="input" placeholder="Không giới hạn" value={set.minutes} onChange={setS('minutes')} /></div>
                            <div className="field field--narrow"><label htmlFor="s-a">Số lượt làm</label><input id="s-a" type="number" min="0" className="input" value={set.attempts} onChange={setS('attempts')} /></div>
                        </div>
                        <span className="text-2" style={{ fontSize: 12, marginTop: -8 }}>Bỏ trống thời gian = không giới hạn. Số lượt làm = 0 nghĩa là không giới hạn.</span>
                        <div className="field">
                            <label htmlFor="s-p">Điểm đạt: {set.pass}%</label>
                            <input id="s-p" type="range" min="0" max="100" step="5" value={set.pass} onChange={setS('pass')} style={{ accentColor: 'var(--primary)' }} />
                        </div>
                        <div className="field-row" style={{ gap: 12 }}>
                            <div className="field" style={{ flex: '1 1 140px' }}><label htmlFor="s-o">Mở lúc</label>
                                <input id="s-o" type="datetime-local" className="input" style={{ fontSize: 14, padding: '0 8px' }} value={set.opens_at} onChange={setS('opens_at')} /></div>
                            <div className="field" style={{ flex: '1 1 140px' }}><label htmlFor="s-c">Đóng lúc</label>
                                <input id="s-c" type="datetime-local" className="input" style={{ fontSize: 14, padding: '0 8px' }} value={set.closes_at} onChange={setS('closes_at')} /></div>
                        </div>
                        <span className="text-2" style={{ fontSize: 12, marginTop: -8 }}>Giờ Việt Nam. Bỏ trống = mở ngay / không đóng.</span>
                        <div className="field"><label htmlFor="s-r">Cho học viên xem đáp án</label>
                            <select id="s-r" className="select" value={set.review_policy} onChange={setS('review_policy')}>
                                {REVIEW.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
                            </select></div>
                        <label className="check" style={{ gap: 10 }}>
                            <input type="checkbox" checked={set.shuffle_questions} onChange={() => setSet((x) => ({ ...x, shuffle_questions: !x.shuffle_questions }))} />
                            Trộn thứ tự câu hỏi
                        </label>
                    </fieldset>
                    <div style={{ padding: '12px 14px', borderRadius: 6, background: 'var(--bg-subtle)', fontSize: 14, lineHeight: 1.6 }} className="text-2">
                        {draft.is_graded ? 'Bài kiểm tra tính điểm' : 'Quiz luyện tập'} · {qs.length} câu, {total} điểm · {Number(set.minutes) > 0 ? `${set.minutes} phút` : 'không giới hạn thời gian'} · {Number(set.attempts) > 0 ? `${set.attempts} lượt` : 'không giới hạn lượt'} · đạt từ {set.pass}%.
                    </div>
                </aside>
            </div>

            {confirm && (
                <ConfirmDialog
                    title={confirm.kind === 'test' ? 'Xóa bài kiểm tra?' : `Xóa câu hỏi ${confirmQIndex}?`}
                    text={confirm.kind === 'test'
                        ? `“${draft.title}” sẽ bị gỡ khỏi khóa học, học viên không còn thấy bài kiểm tra này. Kết quả làm bài đã có vẫn được lưu lại.`
                        : 'Câu hỏi sẽ bị xóa khỏi bài kiểm tra khi bạn nhấn “Lưu”.'}
                    onCancel={() => setConfirm(null)}
                    onConfirm={onConfirm} />
            )}
            {toast}
        </>
    )
}

function QuestionCard({ q, i, n, ro, open, onToggle, onMove, onDelete, upd }) {
    const multi = q.t === 'multiple_choice'
    const tf = q.t === 'true_false'
    const invalid = missingAnswer(q)
    const field = (k) => (e) => { const v = e.target.value; upd((y) => ({ ...y, [k]: v })) }

    const setType = (e) => {
        const nt = e.target.value
        upd((y) => {
            if (nt === 'short_text') return { ...y, t: nt, accept: y.accept.length ? y.accept : [{ id: null, text: '' }] }
            // Đúng/Sai: 2 lựa chọn cố định, giữ đáp án đúng nếu còn hợp lệ
            if (nt === 'true_false') return { ...y, t: nt, o: [{ id: null, text: 'Đúng' }, { id: null, text: 'Sai' }], c: y.c.filter((k) => k < 2).slice(0, 1) }
            const o = y.t === 'true_false' || !y.o.length ? ['', '', '', ''].map((text) => ({ id: null, text })) : y.o
            const c = y.t === 'true_false' ? [] : y.c
            return { ...y, t: nt, o, c: nt === 'single_choice' ? c.slice(0, 1) : c }
        })
    }
    const toggleCorrect = (k) => upd((y) => {
        if (y.t !== 'multiple_choice') return { ...y, c: [k] }
        const c = y.c.includes(k) ? y.c.filter((x) => x !== k) : [...y.c, k].sort()
        return { ...y, c }
    })
    const delOpt = (k) => upd((y) => ({
        ...y, o: y.o.filter((_, j) => j !== k),
        c: y.c.filter((j) => j !== k).map((j) => (j > k ? j - 1 : j)),
    }))
    const setOpt = (k, text) => upd((y) => ({ ...y, o: y.o.map((x, j) => (j === k ? { ...x, text } : x)) }))
    const setAccept = (k, text) => upd((y) => ({ ...y, accept: y.accept.map((x, j) => (j === k ? { ...x, text } : x)) }))

    return (
        <section className={`qe-card${open ? ' is-open' : invalid ? ' is-invalid' : ''}`}>
            <div className="row" style={{ padding: '8px 12px', flexWrap: 'nowrap' }}>
                <button type="button" className="qe-toggle" onClick={onToggle} aria-expanded={open}>
                    <span className="qe-num">{i + 1}</span>
                    <span className={`qe-chip ${TC[q.t]}`}>{TL[q.t]}</span>
                    <span className="qe-preview">{q.q || '(Chưa có nội dung)'}</span>
                    {invalid && <span style={{ flex: 'none', fontSize: 12, fontWeight: 700, color: 'var(--danger)' }}>Thiếu đáp án đúng</span>}
                </button>
                {!ro && (
                    <div className="row" style={{ gap: 4, flex: 'none', flexWrap: 'nowrap' }}>
                        <button type="button" className="btn btn--sm btn--square" style={{ width: 32, minHeight: 32 }} disabled={i === 0} onClick={() => onMove(i, i - 1)} aria-label="Chuyển câu lên">↑</button>
                        <button type="button" className="btn btn--sm btn--square" style={{ width: 32, minHeight: 32 }} disabled={i === n - 1} onClick={() => onMove(i, i + 1)} aria-label="Chuyển câu xuống">↓</button>
                        <button type="button" className="btn btn--sm btn--danger-ghost" style={{ minHeight: 32 }} onClick={onDelete} disabled={q.answered}
                            title={q.answered ? 'Câu đã có học viên trả lời nên không xóa được' : undefined} aria-label={`Xóa câu hỏi ${i + 1}`}>Xóa</button>
                    </div>
                )}
            </div>

            {open && (
                <fieldset className="qe-body" disabled={ro}>
                    <div className="field-row" style={{ gap: 16 }}>
                        <div className="field" style={{ flex: '1 1 220px' }}>
                            <label htmlFor={`qt${q.key}`}>Dạng câu hỏi</label>
                            <select id={`qt${q.key}`} className="select" value={q.t} onChange={setType} disabled={q.answered}>
                                <option value="single_choice">Trắc nghiệm một đáp án</option><option value="multiple_choice">Trắc nghiệm nhiều đáp án</option>
                                <option value="true_false">Đúng / Sai</option><option value="short_text">Tự luận ngắn</option>
                            </select>
                            {q.answered && !ro && <span className="small text-2">Đã có học viên trả lời nên không đổi được dạng câu.</span>}
                        </div>
                        <div className="field" style={{ flex: '0 1 120px' }}>
                            <label htmlFor={`qp${q.key}`}>Điểm</label>
                            <input id={`qp${q.key}`} type="number" min="0" max="100" step="1" className="input" value={q.pts}
                                onChange={(e) => { const v = Math.min(100, Math.max(0, Math.round(Number(e.target.value) || 0))); upd((y) => ({ ...y, pts: v })) }} />
                        </div>
                    </div>
                    <div className="field">
                        <label htmlFor={`qx${q.key}`}>Nội dung câu hỏi</label>
                        <textarea id={`qx${q.key}`} rows={2} className="textarea" value={q.q} onChange={field('q')} />
                    </div>

                    {q.t !== 'short_text' ? (
                        <fieldset>
                            <legend>Đáp án <span style={{ fontWeight: 400 }} className="text-2">· {multi ? 'đánh dấu tất cả đáp án đúng' : tf ? 'chọn Đúng hoặc Sai là đáp án đúng' : 'chọn một đáp án đúng'}</span></legend>
                            {q.o.map((opt, k) => {
                                const correct = q.c.includes(k)
                                return (
                                    <div key={opt.id ?? `n${k}`} className={`qe-opt${correct ? ' is-correct' : ''}`}>
                                        <label className="correct-label">
                                            <input type={multi ? 'checkbox' : 'radio'} name={`cor${q.key}`} checked={correct} onChange={() => toggleCorrect(k)} />Đúng
                                        </label>
                                        <span className="qe-letter">{LETTERS[k]}</span>
                                        <label htmlFor={`o${q.key}_${k}`} className="sr-only">Nội dung đáp án {LETTERS[k]}</label>
                                        <input id={`o${q.key}_${k}`} className="input" style={{ flex: 1, minWidth: 0, minHeight: 40 }} placeholder="Nội dung đáp án" maxLength={1000}
                                            value={opt.text} readOnly={tf} onChange={(e) => setOpt(k, e.target.value)} />
                                        {!tf && <button type="button" className="x-btn" disabled={q.o.length <= 2} onClick={() => delOpt(k)} aria-label={`Xóa đáp án ${LETTERS[k]}`}>×</button>}
                                    </div>
                                )
                            })}
                            {!tf && !ro && q.o.length < MAX_OPTIONS && (
                                <button type="button" className="btn btn--dashed" style={{ alignSelf: 'flex-start', minHeight: 38 }}
                                    onClick={() => upd((y) => ({ ...y, o: [...y.o, { id: null, text: '' }] }))}>+ Thêm đáp án</button>
                            )}
                        </fieldset>
                    ) : (
                        <fieldset>
                            <legend>Đáp án chấp nhận <span style={{ fontWeight: 400 }} className="text-2">· khớp một trong các đáp án là đúng; không phân biệt hoa thường và dấu</span></legend>
                            {q.accept.map((a, k) => (
                                <div key={a.id ?? `n${k}`} className="row" style={{ gap: 8, flexWrap: 'nowrap' }}>
                                    <label htmlFor={`a${q.key}_${k}`} className="sr-only">Đáp án chấp nhận {k + 1}</label>
                                    <input id={`a${q.key}_${k}`} className="input" style={{ flex: 1, minWidth: 0, minHeight: 40, borderColor: 'var(--success-border)', background: '#F4FAF5' }} maxLength={1000}
                                        value={a.text} onChange={(e) => setAccept(k, e.target.value)} />
                                    <button type="button" className="x-btn" disabled={q.accept.length <= 1} aria-label={`Xóa đáp án chấp nhận ${k + 1}`}
                                        onClick={() => upd((y) => ({ ...y, accept: y.accept.filter((_, j) => j !== k) }))}>×</button>
                                </div>
                            ))}
                            {!ro && q.accept.length < MAX_OPTIONS && (
                                <button type="button" className="btn btn--dashed" style={{ alignSelf: 'flex-start', minHeight: 38 }}
                                    onClick={() => upd((y) => ({ ...y, accept: [...y.accept, { id: null, text: '' }] }))}>+ Thêm đáp án chấp nhận</button>
                            )}
                        </fieldset>
                    )}

                    <div className="field">
                        <label htmlFor={`qe${q.key}`}>Giải thích <span style={{ fontWeight: 400 }} className="text-2">· hiện cho học viên khi xem lại</span></label>
                        <textarea id={`qe${q.key}`} rows={2} className="textarea" value={q.e} onChange={field('e')} />
                    </div>
                </fieldset>
            )}
        </section>
    )
}

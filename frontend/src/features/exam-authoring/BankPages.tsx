import { Link } from '@tanstack/react-router'
import { Info } from 'lucide-react'

import { Alert, AlertDescription } from '@/components/ui/alert'
import type { BankFrame } from '@/features/question-bank/place'
import { ListLink } from '@/features/question-bank/place'
import { BankList } from '@/features/question-bank/QuestionBankPage'
import { CreateQuestion, EditQuestion } from '@/features/question-bank/QuestionPage'
import type { QuestionsSearch } from '@/features/question-bank/search'

import { examBank } from './api'
import { ExamHeader, ExamPage, type ExamPageProps } from './ExamPage'

/** The bank of an exam, in the exam's pages (22/12/2026): its course's, shared with the course,
 * or its own without a course. */
function examFrame({ exam, notice, setNotice }: ExamPageProps): BankFrame {
  const place = { kind: 'exam', examId: exam.id } as const
  return {
    place,
    bank: examBank(exam),
    header: (actions) => (
      <ExamHeader exam={exam} notice={notice} setNotice={setNotice}>
        {actions}
      </ExamHeader>
    ),
    crumbs: [
      <Link to="/teach/exams">Kỳ thi</Link>,
      <ListLink place={place}>{exam.title}</ListLink>,
    ],
    note: exam.course ? (
      <Alert
        role="note"
        className="mb-5 rounded-xl border py-3 pl-4"
        dismissKey={`exam-shared-bank:${exam.id}`}
      >
        <Info aria-hidden />
        <AlertDescription className="text-[13px] leading-5">
          <span>
            Kỳ thi dùng chung ngân hàng câu hỏi của khóa{' '}
            <Link
              to="/teach/courses/$courseId/questions"
              params={{ courseId: exam.course.id }}
              className="font-semibold underline-offset-4 hover:underline"
            >
              {exam.course.title}
            </Link>
            . Thay đổi ở đây áp dụng cho cả khóa.
          </span>
        </AlertDescription>
      </Alert>
    ) : null,
  }
}

/** Tab "Ngân hàng câu hỏi" of an exam. */
export function ExamBankPage({
  examId,
  search,
  onSearchChange,
}: {
  examId: string
  search: QuestionsSearch
  onSearchChange: (patch: Partial<QuestionsSearch>) => void
}) {
  return (
    <ExamPage examId={examId}>
      {(props) => (
        <BankList frame={examFrame(props)} search={search} onSearchChange={onSearchChange} />
      )}
    </ExamPage>
  )
}

export function ExamNewQuestionPage({ examId }: { examId: string }) {
  return (
    <ExamPage examId={examId}>{(props) => <CreateQuestion frame={examFrame(props)} />}</ExamPage>
  )
}

export function ExamQuestionPage({ examId, questionId }: { examId: string; questionId: string }) {
  return (
    <ExamPage examId={examId}>
      {(props) => <EditQuestion frame={examFrame(props)} questionId={questionId} />}
    </ExamPage>
  )
}

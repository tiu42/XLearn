import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'

import type { Bank } from './api'

/** Where the bank is shown: in a course's pages, or in an exam's (22/12/2026). An exam of a
 * course shows its course's bank, so the place and the bank are not always the same. */
export type Place = { kind: 'course'; courseId: string } | { kind: 'exam'; examId: string }

/** What the pages of a bank need from the pages around them. */
export type BankFrame = {
  place: Place
  bank: Bank
  /** The header and tabs of the list, with the list's own buttons. */
  header: (actions: ReactNode) => ReactNode
  /** Above the breadcrumb's current page on a question; the last one leads back to the list. */
  crumbs: ReactNode[]
  /** Under the tabs of the list. */
  note?: ReactNode
}

type LinkProps = { place: Place; className?: string; children: ReactNode }

export function ListLink({ place, className, children }: LinkProps) {
  return place.kind === 'course' ? (
    <Link
      to="/teach/courses/$courseId/questions"
      params={{ courseId: place.courseId }}
      className={className}
    >
      {children}
    </Link>
  ) : (
    <Link to="/teach/exams/$examId/bank" params={{ examId: place.examId }} className={className}>
      {children}
    </Link>
  )
}

export function NewQuestionLink({ place, className, children }: LinkProps) {
  return place.kind === 'course' ? (
    <Link
      to="/teach/courses/$courseId/questions/new"
      params={{ courseId: place.courseId }}
      className={className}
    >
      {children}
    </Link>
  ) : (
    <Link
      to="/teach/exams/$examId/bank/new"
      params={{ examId: place.examId }}
      className={className}
    >
      {children}
    </Link>
  )
}

export function QuestionLink({
  place,
  questionId,
  className,
  children,
}: LinkProps & { questionId: string }) {
  return place.kind === 'course' ? (
    <Link
      to="/teach/courses/$courseId/questions/$questionId"
      params={{ courseId: place.courseId, questionId }}
      className={className}
    >
      {children}
    </Link>
  ) : (
    <Link
      to="/teach/exams/$examId/bank/$questionId"
      params={{ examId: place.examId, questionId }}
      className={className}
    >
      {children}
    </Link>
  )
}


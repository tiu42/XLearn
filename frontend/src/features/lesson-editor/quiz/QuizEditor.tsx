import { SegmentedControl } from '@/components/app/SegmentedControl'

import type { AuthoringQuiz, QuizErrors, QuizForm } from './draft'
import { QuizQuestions } from './QuizQuestions'
import { QuizSettings } from './QuizSettings'

export type QuizTab = 'settings' | 'questions'

/** SCR-I05: the settings and the questions of a quiz, saved with the lesson (UC-16 step 3). */
export function QuizEditor({
  lessonId,
  courseId,
  saved,
  quiz,
  errors,
  tab,
  onTab,
  onChange,
}: {
  lessonId: string
  courseId: string
  saved: AuthoringQuiz
  quiz: QuizForm
  errors: QuizErrors
  tab: QuizTab
  onTab: (tab: QuizTab) => void
  onChange: (quiz: QuizForm) => void
}) {
  return (
    <>
      <div className="self-start">
        <SegmentedControl<QuizTab>
          label="Phần của quiz"
          options={[
            { value: 'settings', label: 'Thiết lập', content: 'Thiết lập' },
            {
              value: 'questions',
              label: 'Câu hỏi',
              content: (
                <>
                  Câu hỏi
                  <span className="ml-2 text-xs text-muted-foreground">{quiz.slots.length}</span>
                </>
              ),
            },
          ]}
          value={tab}
          onChange={onTab}
          itemClassName="px-3.5 text-sm font-medium"
        />
      </div>
      {tab === 'settings' ? (
        <QuizSettings quiz={quiz} errors={errors} onChange={onChange} />
      ) : (
        <QuizQuestions
          lessonId={lessonId}
          courseId={courseId}
          saved={saved}
          slots={quiz.slots}
          error={errors.slots}
          onChange={(slots) => onChange({ ...quiz, slots })}
        />
      )}
    </>
  )
}

/** What the attempt page tells the exam detail when it hands over (UC-11 step 5, 4a). */
export type ExamSubmitted = 'LEARNER' | 'TIME' | 'CLOSED'

declare module '@tanstack/react-router' {
  interface HistoryState {
    examSubmitted?: ExamSubmitted
  }
}

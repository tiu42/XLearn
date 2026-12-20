import type { GradingMethod } from './api'

export {
  formatClock,
  formatDateTime,
  formatScore,
  formatSpent,
  formatTimeDate,
} from '@/features/question/format'

export const GRADING_LABEL: Record<GradingMethod, string> = {
  HIGHEST: 'Lượt cao nhất',
  AVERAGE: 'Trung bình các lượt',
  FIRST: 'Lượt đầu tiên',
  LAST: 'Lượt cuối cùng',
}

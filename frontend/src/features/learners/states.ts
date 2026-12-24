/** Everyone not removed is in exactly one; the same names and colours wherever they are shown. */
export const LEARNER_STATES = [
  { state: 'COMPLETED', count: 'completed', label: 'Hoàn thành', fill: 'bg-success' },
  { state: 'IN_PROGRESS', count: 'inProgress', label: 'Đang học', fill: 'bg-[#4c8fd6]' },
  { state: 'NOT_STARTED', count: 'notStarted', label: 'Chưa bắt đầu', fill: 'bg-[#a8a29a]' },
  { state: 'OVERDUE', count: 'overdue', label: 'Quá hạn', fill: 'bg-primary' },
] as const

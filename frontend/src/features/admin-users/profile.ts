import { ApiError } from '@/lib/problem'

export type Profile = {
  fullName: string
  email: string
  employeeCode: string
  departmentId: string
  jobTitleId: string
}

export const EMPTY_PROFILE: Profile = {
  fullName: '',
  email: '',
  employeeCode: '',
  departmentId: '',
  jobTitleId: '',
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** What is wrong before sending, by field. */
export function profileProblems(p: Profile): Partial<Record<keyof Profile, string>> {
  const out: Partial<Record<keyof Profile, string>> = {}
  if (!p.fullName.trim()) out.fullName = 'Nhập họ và tên.'
  if (!EMAIL.test(p.email.trim())) out.email = 'Nhập email hợp lệ.'
  return out
}

/** The server's reasons, by field of the form. */
export function serverProblem(error: unknown, field: string): string | undefined {
  if (!(error instanceof ApiError)) return undefined
  const code = error.fieldErrors(field)[0]?.code
  if (!code) return undefined
  return (
    {
      EMAIL_TAKEN: 'Email này đã có tài khoản.',
      EMPLOYEE_CODE_TAKEN: 'Mã nhân viên đã thuộc tài khoản khác.',
      UNKNOWN_DEPARTMENT: 'Phòng ban đã ngưng dùng.',
      UNKNOWN_JOB_TITLE: 'Chức danh đã ngưng dùng.',
    }[code] ?? error.fieldErrors(field)[0]?.message ?? undefined
  )
}


export function toUpdate(p: Profile) {
  return {
    fullName: p.fullName.trim(),
    email: p.email.trim(),
    employeeCode: p.employeeCode.trim() || null,
    departmentId: p.departmentId || null,
    jobTitleId: p.jobTitleId || null,
  }
}

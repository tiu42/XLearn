/** The tabs of departments and job titles: in use, or stopped. */
export type Use = 'ALL' | 'ACTIVE' | 'INACTIVE'

export const USE_TABS: { value: Use; label: string }[] = [
  { value: 'ALL', label: 'Tất cả' },
  { value: 'ACTIVE', label: 'Đang dùng' },
  { value: 'INACTIVE', label: 'Ngưng dùng' },
]

export function matchesUse({ isActive }: { isActive: boolean }, use: Use): boolean {
  return use === 'ALL' || isActive === (use === 'ACTIVE')
}

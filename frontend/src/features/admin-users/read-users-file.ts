/** Reads the people of an .xlsx in the browser (UC-22 2a): the rows are sent, never the file. */

import type { UserImportRow } from './api'

export const TEMPLATE_URL = '/mau-nhap-nguoi-dung.xlsx'
export const MAX_ROWS = 5000
const MAX_BYTES = 10 * 1024 * 1024
const HEADER_ROWS = 10

export class UsersFileError extends Error {}

const cellText = (cell: unknown) => (cell === null || cell === undefined ? '' : String(cell).trim())
const plain = (text: string) =>
  text.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/gi, 'd').toLowerCase().replace(/\s+/g, ' ')

/** Column titles of the template, without accents; the first that matches wins. */
const COLUMNS: [keyof Omit<UserImportRow, 'rowNo'>, RegExp][] = [
  ['fullName', /^(ho (va )?ten|ho ten|full ?name)/],
  ['email', /^e-?mail/],
  ['employeeCode', /^(ma (nhan vien|nv)|employee)/],
  ['departmentCode', /^(ma )?phong ban|^department/],
  ['jobTitleCode', /^(ma )?chuc danh|^job/],
  ['roles', /^vai tro|^roles?$/],
  ['status', /^trang thai|^status/],
  ['password', /^mat khau|^password/],
]

export async function readUsersFile(file: File): Promise<UserImportRow[]> {
  if (!/\.xlsx$/i.test(file.name)) throw new UsersFileError('Chỉ đọc được tệp Excel .xlsx.')
  if (file.size > MAX_BYTES) throw new UsersFileError('Tệp tối đa 10 MB.')
  let rows: unknown[][]
  try {
    const { readSheet } = await import('read-excel-file/browser')
    rows = await readSheet(file)
  } catch {
    throw new UsersFileError('Không đọc được tệp này. Mở bằng Excel, lưu lại rồi thử lần nữa.')
  }
  const head = rows
    .slice(0, HEADER_ROWS)
    .findIndex((row) => row.some((cell) => /^e-?mail/.test(plain(cellText(cell)))))
  if (head < 0) throw new UsersFileError('Tệp cần có dòng tiêu đề với cột “Email”, như tệp mẫu.')
  const titles = rows[head].map((cell) => plain(cellText(cell)))
  const where = new Map<string, number>()
  for (const [key, pattern] of COLUMNS) {
    const index = titles.findIndex((t, i) => pattern.test(t) && ![...where.values()].includes(i))
    if (index >= 0) where.set(key, index)
  }

  const out: UserImportRow[] = []
  rows.slice(head + 1).forEach((row, i) => {
    const values = Object.fromEntries(
      [...where].map(([key, index]) => [key, cellText(row[index]).slice(0, 500) || null]),
    ) as Omit<UserImportRow, 'rowNo'>
    if (Object.values(values).some(Boolean)) {
      out.push({ rowNo: head + i + 2, ...values })
    }
  })
  if (out.length === 0) throw new UsersFileError('Tệp không có dòng nào dưới tiêu đề.')
  if (out.length > MAX_ROWS) {
    throw new UsersFileError(`Tệp có ${out.length} dòng, tối đa ${MAX_ROWS} dòng mỗi lần.`)
  }
  return out
}

/** The rows with an error, as a CSV Excel opens (UC-22 2a: "tải về được"). */
export function errorRowsCsv(rows: { rowNo: number; email: string; fullName: string; error: string | null }[]) {
  const quote = (v: string) => `"${v.replace(/"/g, '""')}"`
  const lines = [
    ['Dòng', 'Email', 'Họ và tên', 'Lỗi'],
    ...rows.map((r) => [String(r.rowNo), r.email, r.fullName, r.error ?? '']),
  ].map((line) => line.map(quote).join(','))
  return new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
}

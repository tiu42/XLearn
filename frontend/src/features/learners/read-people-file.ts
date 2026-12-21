/** Reads who to assign from an .xlsx file, in the browser: the file itself is never sent. */

export const MAX_PEOPLE = 2000
const MAX_BYTES = 5 * 1024 * 1024
/** The title row may come after a few lines of heading. */
const HEADER_ROWS = 10

export class PeopleFileError extends Error {}

const cellText = (cell: unknown) => (cell === null || cell === undefined ? '' : String(cell).trim())

/** Emails, from the first sheet: those under the column whose title holds "email". */
export async function readPeopleFile(file: File): Promise<string[]> {
  if (!/\.xlsx$/i.test(file.name)) {
    throw new PeopleFileError('Chỉ đọc được tệp Excel .xlsx.')
  }
  if (file.size > MAX_BYTES) throw new PeopleFileError('Tệp tối đa 5 MB.')

  let rows: unknown[][]
  try {
    // Loaded when first needed: few people open this tab.
    const { readSheet } = await import('read-excel-file/browser')
    rows = await readSheet(file)
  } catch {
    throw new PeopleFileError('Không đọc được tệp này. Mở bằng Excel, lưu lại rồi thử lần nữa.')
  }

  const head = rows
    .slice(0, HEADER_ROWS)
    .findIndex((row) => row.some((cell) => /e-?mail/i.test(cellText(cell)) && !cellText(cell).includes('@')))
  if (head < 0) throw new PeopleFileError('Tệp cần có một cột tên là “Email”.')
  const column = rows[head].findIndex((cell) => /e-?mail/i.test(cellText(cell)))

  const people = new Map<string, string>()
  for (const row of rows.slice(head + 1)) {
    const text = cellText(row[column]).slice(0, 200)
    if (text) people.set(text.toLowerCase(), text)
  }
  if (people.size === 0) throw new PeopleFileError('Cột Email không có dòng nào.')
  if (people.size > MAX_PEOPLE) {
    throw new PeopleFileError(
      `Tệp có ${people.size} người, tối đa ${MAX_PEOPLE} người mỗi lần. Hãy chia thành nhiều tệp.`,
    )
  }
  return [...people.values()]
}

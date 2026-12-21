/** Reads questions from an .xlsx or .csv file, in the browser: only the text of the cells is sent. */
import type { ImportRow } from './api'

export const MAX_ROWS = 500
const MAX_BYTES = 5 * 1024 * 1024
const MAX_CELL = 5000
/** The title row may come after a few lines of heading. */
const HEADER_ROWS = 10
const LETTERS = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h']

export class QuestionFileError extends Error {}

type Column = Exclude<keyof ImportRow, 'row' | 'options'>

const TITLES: Record<string, Column> = {
  loại: 'type',
  'loại câu': 'type',
  'câu hỏi': 'stem',
  'nội dung': 'stem',
  'đáp án': 'answer',
  'đáp án đúng': 'answer',
  'giải thích': 'explanation',
  topic: 'topic',
  'chủ đề': 'topic',
  'độ khó': 'difficulty',
  'phạm vi': 'usage',
}

const cellText = (cell: unknown) =>
  cell === null || cell === undefined ? '' : String(cell).trim().normalize('NFC')
/** "Phương án A *" → "phương án a" */
const titleText = (cell: unknown) => cellText(cell).toLowerCase().replace(/\s*\*$/, '')
const optionIndex = (title: string) => LETTERS.indexOf(title.replace(/^phương án /, ''))

/** RFC 4180, with the separator the file uses: Excel writes ";" where the comma is a decimal. */
export function parseCsv(text: string): string[][] {
  const source = text.replace(/^\uFEFF/, '')
  // The line of titles, which may come after a heading without any separator.
  const lines = source.split(/[\r\n]+/, HEADER_ROWS)
  const titles = lines.find((line) => /loại/i.test(line.normalize('NFC'))) ?? lines[0]
  const count = (separator: string) => titles.split(separator).length
  const separator = [',', ';', '\t'].reduce((best, s) => (count(s) > count(best) ? s : best))
  const rows: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < source.length; i += 1) {
    const char = source[i]
    if (quoted) {
      if (char !== '"') cell += char
      else if (source[i + 1] === '"') {
        cell += '"'
        i += 1
      } else quoted = false
    } else if (char === '"' && cell === '') quoted = true
    else if (char === separator) {
      row.push(cell)
      cell = ''
    } else if (char === '\n' || char === '\r') {
      if (char === '\r' && source[i + 1] === '\n') i += 1
      rows.push([...row, cell])
      row = []
      cell = ''
    } else cell += char
  }
  if (cell || row.length) rows.push([...row, cell])
  return rows
}

async function readCells(file: File): Promise<unknown[][]> {
  if (/\.csv$/i.test(file.name)) {
    const bytes = await file.arrayBuffer()
    try {
      return parseCsv(new TextDecoder('utf-8', { fatal: true }).decode(bytes))
    } catch {
      throw new QuestionFileError('Tệp CSV cần lưu ở dạng “CSV UTF-8”.')
    }
  }
  try {
    // Loaded when first needed.
    const { readSheet } = await import('read-excel-file/browser')
    return await readSheet(file)
  } catch {
    throw new QuestionFileError('Không đọc được tệp này. Mở bằng Excel, lưu lại rồi thử lần nữa.')
  }
}

/** The questions of the first sheet, one a row, as text. What they mean is for the server. */
export async function readQuestionFile(file: File): Promise<ImportRow[]> {
  if (!/\.(xlsx|csv)$/i.test(file.name)) {
    throw new QuestionFileError('Chỉ đọc được tệp Excel .xlsx hoặc CSV.')
  }
  if (file.size > MAX_BYTES) throw new QuestionFileError('Tệp tối đa 5 MB.')
  const cells = await readCells(file)

  const head = cells.slice(0, HEADER_ROWS).findIndex((row) => {
    const fields = row.map((cell) => TITLES[titleText(cell)])
    return fields.includes('type') && fields.includes('stem')
  })
  if (head < 0) {
    throw new QuestionFileError('Tệp cần có dòng tiêu đề với cột “Loại” và “Câu hỏi”. Xem tệp mẫu.')
  }
  const titles = cells[head].map(titleText)

  const rows: ImportRow[] = []
  cells.slice(head + 1).forEach((line, index) => {
    const texts = line.map(cellText)
    if (!texts.some(Boolean)) return
    const row: ImportRow = { row: head + index + 2 }
    const options = LETTERS.map(() => '')
    titles.forEach((title, column) => {
      const text = texts[column] ?? ''
      if (text.length > MAX_CELL) {
        throw new QuestionFileError(`Dòng ${row.row} có ô dài quá 5.000 ký tự.`)
      }
      const field = TITLES[title]
      if (field) row[field] = text
      else if (optionIndex(title) >= 0) options[optionIndex(title)] = text
    })
    rows.push({ ...row, options })
  })
  if (rows.length === 0) throw new QuestionFileError('Tệp không có câu hỏi nào.')
  if (rows.length > MAX_ROWS) {
    throw new QuestionFileError(
      `Tệp có ${rows.length} câu, tối đa ${MAX_ROWS} câu mỗi lần. Hãy chia thành nhiều tệp.`,
    )
  }
  return rows
}

const HEADER = [
  'Loại', 'Câu hỏi', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H',
  'Đáp án', 'Giải thích', 'Topic', 'Độ khó', 'Phạm vi',
]

const SAMPLES: string[][] = [
  ['1 đáp án', 'Nhận email lạ có đính kèm, bạn làm gì trước?', 'Mở tệp', 'Báo bộ phận IT', 'Chuyển cho đồng nghiệp', '', '', '', '', '', 'B', 'Báo trước khi mở.', '', 'Dễ', 'Luyện tập'],
  ['Nhiều đáp án', 'Dấu hiệu của email lừa đảo?', 'Sai tên miền', 'Giục làm gấp', 'Có chữ ký', '', '', '', '', '', 'A, B', '', '', 'Trung bình', 'Cả hai'],
  ['Đúng/Sai', 'Có thể dùng chung mật khẩu trong nhóm.', '', '', '', '', '', '', '', '', 'Sai', '', '', 'Dễ', 'Luyện tập'],
  ['Điền từ', 'Xác thực ___ yếu tố.', '', '', '', '', '', '', '', '', 'hai; 2', '', '', 'Trung bình', 'Kỳ thi'],
  ['Tự luận ngắn', 'Nêu các bước xử lý sự cố.', '', '', '', '', '', '', '', '', '', '', '', 'Khó', 'Kỳ thi'],
]

const quoted = (text: string) => (/[",;\t\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text)

function downloadCsv(name: string, rows: string[][]) {
  // The mark at the start tells Excel that the file is UTF-8.
  const text = `\uFEFF${rows.map((row) => row.map(quoted).join(',')).join('\r\n')}\r\n`
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const downloadTemplate = () => downloadCsv('mau-cau-hoi.csv', [HEADER, ...SAMPLES])

/** The rows left out and why, ready to be corrected and imported again. */
export function downloadFailedRows(rows: ImportRow[], reasons: Map<number, string>) {
  downloadCsv('cau-hoi-loi.csv', [
    [...HEADER, 'Lỗi'],
    ...rows
      .filter((row) => reasons.has(row.row))
      .map((row) => [
        row.type ?? '',
        row.stem ?? '',
        ...LETTERS.map((_, i) => row.options?.[i] ?? ''),
        row.answer ?? '',
        row.explanation ?? '',
        row.topic ?? '',
        row.difficulty ?? '',
        row.usage ?? '',
        reasons.get(row.row) ?? '',
      ]),
  ])
}

import { useId, useRef, useState } from 'react'
import { Download, FileSpreadsheet } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogBody,
  DialogClose,
  DialogContent,
  DialogFooter,
} from '@/components/ui/dialog'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  useCheckImport,
  useImport,
  type Bank,
  type ImportResult,
  type ImportRow,
} from './api'
import {
  downloadFailedRows,
  downloadTemplate,
  MAX_ROWS,
  QuestionFileError,
  readQuestionFile,
} from './read-question-file'

type RowError = ImportResult['errors'][number]

const FIELD: Record<string, string> = {
  type: 'Loại',
  stem: 'Câu hỏi',
  options: 'Phương án',
  answer: 'Đáp án',
  explanation: 'Giải thích',
  topic: 'Topic',
  difficulty: 'Độ khó',
  usage: 'Phạm vi',
}

function reason({ field, code, value }: RowError): string {
  switch (code) {
    case 'REQUIRED':
      return `Thiếu ${FIELD[field]?.toLowerCase() ?? field}.`
    case 'UNKNOWN':
      return `${FIELD[field]} “${value}” không đúng, xem tệp mẫu.`
    case 'NOT_FOUND':
      return `Ngân hàng chưa có topic “${value}”.`
    case 'NOT_AN_OPTION':
      return `Đáp án “${value}” không phải phương án nào của câu.`
    case 'OPTION_COUNT':
      return 'Số phương án không đúng (2–8; đúng/sai có 2).'
    case 'OPTIONS_NOT_ALLOWED':
      return 'Loại câu này không có phương án.'
    case 'NEEDS_TWO_RIGHT_OPTIONS':
      return 'Câu nhiều đáp án cần ít nhất hai phương án đúng.'
    case 'NEEDS_ONE_RIGHT_OPTION':
      return 'Loại câu này cần đúng một phương án đúng.'
    case 'ANSWER_REQUIRED':
      return 'Câu điền từ cần ít nhất một đáp án.'
    default:
      return `${FIELD[field] ?? 'Nội dung'} quá dài hoặc không hợp lệ.`
  }
}

/** UC-19 3a (Figma 341:17629): the file is read here, checked by the server, then confirmed. */
export function ImportDialog({ bank, onClose }: { bank: Bank; onClose: () => void }) {
  const uid = useId()
  const input = useRef<HTMLInputElement>(null)
  const latest = useRef(0)
  const [file, setFile] = useState<{ name: string; rows: ImportRow[] } | null>(null)
  const [reading, setReading] = useState(false)
  const [fileError, setFileError] = useState<string | null>(null)
  const [approve, setApprove] = useState(false)
  const check = useCheckImport(bank)
  const save = useImport(bank)
  const result = check.data

  async function read(picked: File) {
    const turn = (latest.current += 1)
    setReading(true)
    setFileError(null)
    setFile(null)
    check.reset()
    save.reset()
    try {
      const rows = await readQuestionFile(picked)
      if (turn !== latest.current) return
      setFile({ name: picked.name, rows })
      check.mutate(rows)
    } catch (error) {
      if (turn !== latest.current) return
      setFileError(
        error instanceof QuestionFileError ? error.message : 'Không đọc được tệp này.',
      )
    } finally {
      if (turn === latest.current) setReading(false)
    }
  }

  if (save.data) {
    return (
      <Dialog open onOpenChange={(open) => !open && onClose()}>
        <DialogContent title={`Đã nhập ${save.data.createdCount} câu hỏi`}>
          <DialogBody>
            <p className="text-sm leading-[21px]">
              Các câu ở trạng thái {approve ? 'Đã duyệt' : 'Nháp'}
              {save.data.errorCount ? `; ${save.data.errorCount} dòng lỗi được bỏ qua` : ''}.
            </p>
          </DialogBody>
          <DialogFooter>
            <Button size="m" onClick={onClose}>
              Xong
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )
  }

  const step = result ? 2 : 1
  return (
    <Dialog open onOpenChange={(open) => !open && !save.isPending && onClose()}>
      <DialogContent title="Nhập câu hỏi từ Excel / CSV" className="w-[640px]">
        <DialogBody>
          <ol className="flex flex-wrap gap-x-6 gap-y-1 text-[13px] leading-5">
            {['Tải tệp', 'Kiểm tra', 'Nhập'].map((label, i) => (
              <li
                key={label}
                aria-current={step === i + 1 ? 'step' : undefined}
                className={cn(
                  'text-muted-foreground',
                  step === i + 1 && 'font-semibold text-foreground',
                )}
              >
                {i + 1}. {label}
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-dashed border-input p-4">
            <FileSpreadsheet aria-hidden className="size-6 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1 text-sm leading-[21px]">
              <p className="truncate font-semibold">{file ? file.name : 'Tệp .xlsx hoặc .csv'}</p>
              <p className="text-[13px] leading-5 text-muted-foreground">
                {file ? `${file.rows.length} câu.` : `Mỗi dòng một câu, tối đa ${MAX_ROWS} câu.`}
              </p>
            </div>
            <Button variant="ghost" size="s" onClick={downloadTemplate}>
              <Download aria-hidden />
              Tải tệp mẫu
            </Button>
            <Button
              variant="outline"
              size="s"
              className="border-input bg-surface"
              disabled={reading || save.isPending}
              onClick={() => input.current?.click()}
            >
              {reading ? 'Đang đọc…' : file ? 'Chọn tệp khác' : 'Chọn tệp'}
            </Button>
            <input
              ref={input}
              type="file"
              accept=".xlsx,.csv"
              hidden
              onChange={(e) => {
                const picked = e.target.files?.[0]
                e.target.value = '' // the same file can be picked again after a change
                if (picked) void read(picked)
              }}
            />
          </div>
          {fileError || check.error || save.error ? (
            <p role="alert" className="text-[13px] leading-5 text-destructive">
              {fileError ?? errorMessage(check.error ?? save.error)}
            </p>
          ) : null}
          {check.isError && file ? (
            <Button
              variant="outline"
              size="s"
              className="self-start"
              onClick={() => check.mutate(file.rows)}
            >
              Kiểm tra lại
            </Button>
          ) : null}
          {check.isPending ? (
            <p role="status" className="text-[13px] leading-5 text-muted-foreground">
              Đang kiểm tra…
            </p>
          ) : null}
          {result && file ? <Checked result={result} rows={file.rows} /> : null}
          {result?.validCount ? (
            <label htmlFor={`${uid}-approve`} className="flex items-start gap-2.5 text-sm">
              <Checkbox
                id={`${uid}-approve`}
                className="mt-0.5"
                checked={approve}
                onCheckedChange={(checked) => setApprove(checked === true)}
              />
              Đặt trạng thái Đã duyệt cho câu nhập vào (mặc định: Nháp)
            </label>
          ) : null}
        </DialogBody>
        <DialogFooter>
          <DialogClose asChild>
            <Button
              variant="outline"
              size="m"
              className="border-input bg-surface"
              disabled={save.isPending}
            >
              Hủy
            </Button>
          </DialogClose>
          <Button
            size="m"
            disabled={!file || !result?.validCount || save.isPending}
            onClick={() => file && save.mutate({ rows: file.rows, approve })}
          >
            {save.isPending
              ? 'Đang nhập…'
              : result
                ? `Nhập ${result.validCount} câu hợp lệ`
                : 'Nhập'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Checked({ result, rows }: { result: ImportResult; rows: ImportRow[] }) {
  return (
    <>
      <dl className="grid grid-cols-2 gap-3" role="status">
        <div className="rounded-xl border p-3.5">
          <dt className="text-[13px] text-muted-foreground">Hợp lệ</dt>
          <dd className="text-xl font-bold text-success">{result.validCount}</dd>
        </div>
        <div className="rounded-xl border p-3.5">
          <dt className="text-[13px] text-muted-foreground">Lỗi</dt>
          <dd className="text-xl font-bold text-primary-700">{result.errorCount}</dd>
        </div>
      </dl>
      {result.errors.length ? (
        <section aria-label="Dòng lỗi">
          <div className="mb-1.5 flex items-center justify-between gap-3">
            <h3 className="text-sm font-semibold">Dòng lỗi</h3>
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                downloadFailedRows(rows, new Map(result.errors.map((e) => [e.row, reason(e)])))
              }
            >
              <Download aria-hidden />
              Tải dòng lỗi
            </Button>
          </div>
          <ul className="max-h-56 divide-y overflow-y-auto rounded-xl border text-[13px] leading-5">
            {result.errors.map((error) => (
              <li key={error.row} className="flex gap-3 px-3.5 py-2">
                <span className="w-16 shrink-0 font-semibold">Dòng {error.row}</span>
                <span className="wrap-anywhere">{reason(error)}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
  )
}

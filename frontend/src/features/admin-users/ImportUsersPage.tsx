import { useRef, useState } from 'react'
import { Link } from '@tanstack/react-router'
import { CircleCheck, Download, FileSpreadsheet } from 'lucide-react'

import { Breadcrumb } from '@/components/app/Breadcrumb'
import { PageHeader } from '@/components/app/PageHeader'
import { SegmentedControl } from '@/components/app/SegmentedControl'
import { StatCards } from '@/components/app/StatCards'
import { Pill } from '@/components/app/course/Pill'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { errorMessage } from '@/lib/problem'
import { cn } from '@/lib/utils'

import {
  useApplyImport,
  usePreviewImport,
  type ImportAction,
  type ImportCounts,
  type UserImportPreview,
  type UserImportRow,
} from './api'
import { errorRowsCsv, readUsersFile, TEMPLATE_URL, UsersFileError } from './read-users-file'
import { Card } from './UserFields'
import { UserTabs } from './UserTabs'

const HEAD = 'px-3 py-2.5 text-left text-xs font-medium text-muted-foreground first:pl-5 last:pr-5'
const CELL = 'px-3 py-3 align-middle text-sm leading-[21px] first:pl-5 last:pr-5'

const ACTIONS: Record<ImportAction, { label: string; tone: 'success' | 'warning' | 'neutral' | 'brand' }> = {
  CREATE: { label: 'Tạo mới', tone: 'success' },
  UPDATE: { label: 'Cập nhật', tone: 'warning' },
  DISABLE: { label: 'Vô hiệu hóa', tone: 'neutral' },
  UNCHANGED: { label: 'Không đổi', tone: 'neutral' },
  ERROR: { label: 'Lỗi', tone: 'brand' },
}

const TABS: { value: ImportAction | undefined; label: string; count: keyof ImportCounts | 'all' }[] = [
  { value: undefined, label: 'Tất cả', count: 'all' },
  { value: 'CREATE', label: 'Tạo mới', count: 'create' },
  { value: 'UPDATE', label: 'Cập nhật', count: 'update' },
  { value: 'DISABLE', label: 'Vô hiệu hóa', count: 'disable' },
  { value: 'ERROR', label: 'Lỗi', count: 'error' },
]

type Loaded = { fileName: string; rows: UserImportRow[]; preview: UserImportPreview }

/** SCR-A05 Nhập người dùng từ Excel (UC-22 2a), Figma 353:20295 + 353:20637. */
export function ImportUsersPage() {
  const input = useRef<HTMLInputElement>(null)
  const preview = usePreviewImport()
  const apply = useApplyImport()
  const [loaded, setLoaded] = useState<Loaded | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [reading, setReading] = useState(false)
  const [tab, setTab] = useState<ImportAction | undefined>(undefined)
  const [done, setDone] = useState<ImportCounts | null>(null)

  const choose = async (file: File | undefined) => {
    if (!file) return
    setFileError(null)
    setDone(null)
    apply.reset()
    setReading(true)
    try {
      const rows = await readUsersFile(file)
      const result = await preview.mutateAsync({ fileName: file.name, rows })
      setLoaded({ fileName: file.name, rows, preview: result })
      setTab(undefined)
    } catch (error) {
      setFileError(error instanceof UsersFileError ? error.message : errorMessage(error))
    } finally {
      setReading(false)
      if (input.current) input.current.value = ''
    }
  }

  const counts = loaded?.preview.counts
  const toApply = counts ? counts.create + counts.update + counts.disable : 0
  const shown = loaded?.preview.rows.filter((r) =>
    tab ? r.action === tab : r.action !== 'UNCHANGED',
  )
  const errors = loaded?.preview.rows.filter((r) => r.action === 'ERROR') ?? []

  const download = () => {
    const url = URL.createObjectURL(errorRowsCsv(errors))
    const a = document.createElement('a')
    a.href = url
    a.download = 'dong-loi.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  const picker = (
    <>
      <input
        ref={input}
        type="file"
        accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => void choose(e.target.files?.[0])}
      />
      <Button
        type="button"
        variant={loaded ? 'outline' : 'default'}
        size="m"
        className={loaded ? 'border-input bg-surface' : undefined}
        disabled={reading || apply.isPending}
        onClick={() => input.current?.click()}
      >
        <FileSpreadsheet aria-hidden />
        {reading ? 'Đang kiểm tra…' : loaded ? 'Chọn tệp khác' : 'Chọn tệp Excel'}
      </Button>
    </>
  )

  return (
    <>
      <Breadcrumb parent={<Link to="/admin/users">Người dùng</Link>} current="Nhập từ Excel" />
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title={loaded && !done ? 'Xem trước khi nhập' : 'Nhập người dùng từ Excel'}
          description={
            loaded
              ? `${loaded.fileName} · ${loaded.rows.length} dòng`
              : 'Tạo mới, cập nhật hoặc vô hiệu hóa nhiều tài khoản một lần'
          }
        />
        {loaded && !done ? (
          <div className="flex flex-wrap gap-3">
            {errors.length ? (
              <Button
                type="button"
                variant="outline"
                size="m"
                className="border-input bg-surface"
                onClick={download}
              >
                Tải dòng lỗi
                <Download aria-hidden />
              </Button>
            ) : null}
            <Button type="button" variant="ghost" size="m" onClick={() => setLoaded(null)}>
              Hủy
            </Button>
            <Button
              type="button"
              size="m"
              disabled={toApply === 0 || apply.isPending}
              onClick={() =>
                apply.mutate(
                  { fileName: loaded.fileName, rows: loaded.rows },
                  { onSuccess: setDone },
                )
              }
            >
              {apply.isPending ? 'Đang áp dụng…' : `Xác nhận áp dụng ${toApply} dòng`}
            </Button>
          </div>
        ) : null}
      </div>
      <UserTabs />
      {fileError || apply.error ? (
        <p role="alert" className="mb-4 text-sm text-primary-700">
          {fileError ?? errorMessage(apply.error)}
        </p>
      ) : null}
      {done ? (
        <Alert variant="success" className="mb-5">
          <CircleCheck />
          <AlertDescription className="text-[13px] leading-5">
            Đã áp dụng: {done.create} tạo mới, {done.update} cập nhật, {done.disable} vô hiệu hóa
            {done.error ? `; ${done.error} dòng lỗi được bỏ qua` : ''}.{' '}
            <Link to="/admin/users" className="font-semibold underline">
              Về danh sách người dùng
            </Link>
          </AlertDescription>
        </Alert>
      ) : null}

      {!loaded || done ? (
        <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
          <Card title="Chọn tệp">
            <p className="mb-4 text-[13px] leading-5 text-muted-foreground">
              Tệp .xlsx theo mẫu, tối đa 5000 dòng. Email đã có tài khoản thì cập nhật tài khoản đó;
              Trạng thái “Nghỉ việc” thì vô hiệu hóa. Ô Vai trò để trống thì giữ nguyên vai trò;
              vai trò Admin chỉ gán trên trang người dùng. Hệ thống kiểm tra từng dòng và cho xem
              trước, chưa ghi gì cho tới khi bạn xác nhận.
            </p>
            {picker}
          </Card>
          <Card title="Tệp mẫu">
            <p className="mb-3 text-[13px] leading-5 text-muted-foreground">
              Cột: Họ và tên, Email, Mã nhân viên, Mã phòng ban, Mã chức danh, Vai trò (Instructor,
              Quản lý đào tạo), Trạng thái (Hoạt động / Nghỉ việc), Mật khẩu ban đầu (bắt buộc với
              tài khoản mới).
            </p>
            <Button asChild variant="ghost" size="s">
              <a href={TEMPLATE_URL} download>
                Tải tệp mẫu
                <Download aria-hidden />
              </a>
            </Button>
          </Card>
        </div>
      ) : (
        <>
          <StatCards
            cards={[
              { label: 'Tạo mới', value: counts?.create, caption: 'Mật khẩu ban đầu theo cột trong tệp' },
              { label: 'Cập nhật', value: counts?.update, caption: 'Đổi thông tin, phòng ban, vai trò' },
              { label: 'Vô hiệu hóa', value: counts?.disable, caption: 'Trạng thái “Nghỉ việc” trong tệp' },
              { label: 'Lỗi', value: counts?.error, caption: 'Không được áp dụng' },
            ]}
          />
          <section aria-label="Các dòng của tệp" className="overflow-hidden rounded-2xl border bg-card">
            <div className="flex flex-wrap items-center gap-3 px-5 py-4">
              <SegmentedControl
                label="Lọc theo thao tác"
                options={TABS.map((t) => ({
                  value: t.value,
                  label: t.label,
                  content: (
                    <>
                      {t.label}
                      <span className="text-xs font-medium text-muted-foreground">
                        {t.count === 'all'
                          ? (counts?.create ?? 0) +
                            (counts?.update ?? 0) +
                            (counts?.disable ?? 0) +
                            (counts?.error ?? 0)
                          : counts?.[t.count]}
                      </span>
                    </>
                  ),
                }))}
                value={tab}
                onChange={setTab}
                itemClassName="gap-2 px-3 text-sm font-medium aria-pressed:font-semibold"
              />
              <div className="ml-auto">{picker}</div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px]">
                <thead className="bg-subtle">
                  <tr>
                    <th className={cn(HEAD, 'w-[72px]')}>Dòng</th>
                    <th className={cn(HEAD, 'w-[280px]')}>Người dùng</th>
                    <th className={cn(HEAD, 'w-[130px]')}>Thao tác</th>
                    <th className={HEAD}>Thay đổi / lỗi</th>
                  </tr>
                </thead>
                <tbody>
                  {shown?.map((row) => (
                    <tr
                      key={row.rowNo}
                      className={cn('border-t', row.action === 'ERROR' && 'bg-brand-subtle')}
                    >
                      <td className={CELL}>{row.rowNo}</td>
                      <td className={cn(CELL, 'max-w-0')}>
                        <span className="block truncate font-semibold">{row.fullName || '—'}</span>
                        <span className="block truncate text-[13px] text-muted-foreground">
                          {row.email || '—'}
                        </span>
                      </td>
                      <td className={CELL}>
                        <Pill tone={ACTIONS[row.action].tone}>{ACTIONS[row.action].label}</Pill>
                      </td>
                      <td
                        className={cn(CELL, row.action === 'ERROR' && 'text-primary-700')}
                      >
                        {row.error ?? row.changes.join(' · ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {shown?.length === 0 ? (
                <p className="border-t px-5 py-8 text-center text-sm text-muted-foreground">
                  Không có dòng nào.
                </p>
              ) : null}
            </div>
            <p className="border-t px-5 py-3 text-[13px] text-muted-foreground">
              {counts?.unchanged ? `${counts.unchanged} dòng không có gì thay đổi được ẩn. ` : ''}
              Người bị vô hiệu hóa bị thu hồi mọi phiên đăng nhập. Lịch sử học và chứng chỉ được
              giữ lại.
            </p>
          </section>
        </>
      )}
    </>
  )
}

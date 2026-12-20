import { Link } from '@tanstack/react-router'
import { ShieldX } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { Button } from '@/components/ui/button'

/**
 * UC-10 3b, UC-11 2a (Figma 365:22425): an exam that needs Safe Exam Browser, opened
 * elsewhere. No rules, no way in, no download or guide.
 */
export function SebRequired({ title }: { title: string }) {
  return (
    <EmptyState
      icon={<ShieldX />}
      title="Không được phép truy cập"
      description={`Kỳ thi${title ? ` “${title}”` : ' này'} chỉ làm được bằng Safe Exam Browser. Hãy mở kỳ thi bằng tệp cấu hình do giảng viên cung cấp.`}
      action={
        <Button asChild variant="outline" size="m" className="bg-surface">
          <Link to="/exams">Về trang Kỳ thi</Link>
        </Button>
      }
    />
  )
}

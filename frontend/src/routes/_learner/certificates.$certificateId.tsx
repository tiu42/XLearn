import { createFileRoute, Link } from '@tanstack/react-router'
import { Shield } from 'lucide-react'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { Button } from '@/components/ui/button'

// Placeholder for SCR-L21 Chi tiết chứng chỉ (UC-14): preview, PDF and verification code.
export const Route = createFileRoute('/_learner/certificates/$certificateId')({
  component: CertificateDetailPlaceholder,
})

function CertificateDetailPlaceholder() {
  return (
    <>
      <PageHeader title="Chi tiết chứng chỉ" />
      <EmptyState
        icon={<Shield />}
        title="Trang chi tiết chứng chỉ đang được xây dựng"
        description="Bản xem trước, tệp PDF và mã xác minh của chứng chỉ sẽ có ở đây."
        action={
          <Button asChild variant="outline" size="m" className="bg-surface">
            <Link to="/certificates">Về danh sách chứng chỉ</Link>
          </Button>
        }
      />
    </>
  )
}

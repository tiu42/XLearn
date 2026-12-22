import { createFileRoute } from '@tanstack/react-router'

import { CertificateLayoutPage } from '@/features/admin-certificates/CertificateLayoutPage'

// SCR-A10 Mẫu chứng chỉ (UC-22 step 6).
export const Route = createFileRoute('/admin/certificate-template')({
  component: CertificateLayoutPage,
})

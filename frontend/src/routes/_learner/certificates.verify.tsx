import { createFileRoute } from '@tanstack/react-router'

import { CertificateVerifyPage } from '@/features/certificates/CertificateVerifyPage'
import { parseVerifySearch } from '@/features/certificates/search'

// Xác minh chứng chỉ (UC-14 3a), the link copied from a certificate and its QR code.
export const Route = createFileRoute('/_learner/certificates/verify')({
  validateSearch: parseVerifySearch,
  component: VerifyRoute,
})

function VerifyRoute() {
  const navigate = Route.useNavigate()
  const { code } = Route.useSearch()
  return (
    <CertificateVerifyPage
      code={code}
      onCheck={(next) => void navigate({ search: { code: next }, replace: true })}
    />
  )
}

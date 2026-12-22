import { createFileRoute } from '@tanstack/react-router'

import { AdminCertificatesPage } from '@/features/certificate-admin/AdminCertificatesPage'
import { parseAdminCertificatesSearch } from '@/features/certificate-admin/search'

// Every certificate, revoked ones too; renewing and revoking (backlog section 5).
export const Route = createFileRoute('/admin/certificates')({
  validateSearch: parseAdminCertificatesSearch,
  component: CertificatesRoute,
})

function CertificatesRoute() {
  const navigate = Route.useNavigate()
  return (
    <AdminCertificatesPage
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}

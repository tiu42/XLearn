import { createFileRoute } from '@tanstack/react-router'

import { CertificateListPage } from '@/features/certificates/CertificateListPage'
import { parseCertificatesSearch } from '@/features/certificates/search'

// SCR-L13 Chứng chỉ (UC-13).
export const Route = createFileRoute('/_learner/certificates/')({
  validateSearch: parseCertificatesSearch,
  component: CertificatesRoute,
})

function CertificatesRoute() {
  const navigate = Route.useNavigate()
  const { me } = Route.useRouteContext()
  return (
    <CertificateListPage
      search={Route.useSearch()}
      holder={me.displayName}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}

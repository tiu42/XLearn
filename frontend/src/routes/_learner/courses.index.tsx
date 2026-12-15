import { createFileRoute } from '@tanstack/react-router'

import { CatalogPage } from '@/features/catalog/CatalogPage'
import { parseCatalogSearch } from '@/features/catalog/search'

// SCR-L04 Danh mục khóa học: only courses open to self-enrolment.
export const Route = createFileRoute('/_learner/courses/')({
  validateSearch: parseCatalogSearch,
  component: CatalogRoute,
})

function CatalogRoute() {
  const navigate = Route.useNavigate()
  return (
    <CatalogPage
      search={Route.useSearch()}
      onSearchChange={(patch) =>
        void navigate({ search: (prev) => ({ ...prev, ...patch }), replace: true })
      }
    />
  )
}

import { createFileRoute } from '@tanstack/react-router'

import { certificateQuery } from '@/features/certificates/api'
import { CertificateDetailPage } from '@/features/certificates/CertificateDetailPage'

// SCR-L21 Chi tiết chứng chỉ (UC-14).
export const Route = createFileRoute('/_learner/certificates/$certificateId')({
  // Starts the request (also on hover) without holding the navigation.
  loader: ({ context, params }) => {
    void context.queryClient.prefetchQuery(certificateQuery(params.certificateId))
  },
  component: CertificateRoute,
})

function CertificateRoute() {
  const { certificateId } = Route.useParams()
  return <CertificateDetailPage key={certificateId} certificateId={certificateId} />
}

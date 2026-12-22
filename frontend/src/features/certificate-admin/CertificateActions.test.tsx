import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { CertificateActions } from './CertificateActions'

const post = vi.hoisted(() => vi.fn())
vi.mock('@/lib/api', () => ({ api: { POST: post } }))

const CERTIFICATE = {
  id: '0193b6a0-0000-7000-8000-000000000001',
  title: 'An toàn thông tin',
  holderName: 'Nguyễn Minh Anh',
  expiresAt: null,
}

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

async function open(item: string) {
  const user = userEvent.setup()
  render(<CertificateActions certificate={CERTIFICATE} />, { wrapper })
  await user.click(screen.getByRole('button', { name: /Thao tác với chứng chỉ/ }))
  await user.click(await screen.findByRole('menuitem', { name: item }))
  return user
}

describe('CertificateActions', () => {
  beforeEach(() => {
    post.mockResolvedValue({ response: new Response(null, { status: 204 }) })
  })

  it('asks for a reason before revoking', async () => {
    const user = await open('Thu hồi')
    await user.click(screen.getByRole('button', { name: 'Thu hồi' }))
    expect(screen.getByText('Vui lòng nhập lý do thu hồi.')).toBeInTheDocument()
    expect(post).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('Lý do'), '  Gian lận  ')
    await user.click(screen.getByRole('button', { name: 'Thu hồi' }))
    expect(post).toHaveBeenCalledWith('/certificates/{certificateId}/revoke', {
      params: { path: { certificateId: CERTIFICATE.id } },
      body: { reason: 'Gian lận' },
    })
  })

  it('renews without an end date when "Vô thời hạn" stays ticked', async () => {
    const user = await open('Gia hạn')
    expect(screen.getByLabelText('Vô thời hạn')).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'Gia hạn' }))
    expect(post).toHaveBeenCalledWith('/certificates/{certificateId}/renew', {
      params: { path: { certificateId: CERTIFICATE.id } },
      body: { expiresAt: null },
    })
  })

  it('needs a date once "Vô thời hạn" is unticked, and shows the server refusal', async () => {
    post.mockResolvedValue({
      response: new Response(null, { status: 409 }),
      error: { code: 'CERTIFICATE_REVOKED', title: 'Chứng chỉ đã bị thu hồi', status: 409 },
    })
    const user = await open('Gia hạn')
    await user.click(screen.getByLabelText('Vô thời hạn'))
    await user.click(screen.getByRole('button', { name: 'Gia hạn' }))
    expect(screen.getByText('Chọn ngày hết hạn mới.')).toBeInTheDocument()
    expect(post).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText('Còn hiệu lực đến hết ngày'), '2099-01-31')
    await user.click(screen.getByRole('button', { name: 'Gia hạn' }))
    expect(post).toHaveBeenCalledWith(
      '/certificates/{certificateId}/renew',
      expect.objectContaining({ body: { expiresAt: '2099-01-31' } }),
    )
    expect(await screen.findByRole('alert')).toHaveTextContent(/thu hồi/)
  })
})

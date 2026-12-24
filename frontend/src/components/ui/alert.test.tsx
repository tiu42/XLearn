import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { Alert } from './alert'

const close = () => fireEvent.click(screen.getByRole('button', { name: 'Đóng thông báo' }))

describe('Alert', () => {
  it('has no close button unless asked for', () => {
    render(<Alert>Lỗi</Alert>)
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('comes back when drawn anew without a key, and stays closed with one', () => {
    const notices = (
      <>
        <Alert dismissible>Lần này</Alert>
        <Alert dismissKey="test:kept">Mọi trang</Alert>
      </>
    )
    const first = render(notices)
    for (const button of screen.getAllByRole('button')) fireEvent.click(button)
    expect(screen.queryByRole('alert')).toBeNull()
    first.unmount()
    render(notices)
    expect(screen.getByRole('alert').textContent).toBe('Lần này')
  })

  it('leaves closing to the one who holds the message', () => {
    const onDismiss = vi.fn()
    render(<Alert onDismiss={onDismiss}>Tệp quá lớn</Alert>)
    close()
    expect(onDismiss).toHaveBeenCalledOnce()
    expect(screen.getByRole('alert')).toBeTruthy()
  })
})

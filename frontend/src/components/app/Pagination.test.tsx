import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Pagination } from './Pagination'

describe('Pagination', () => {
  it('shows the rows of this page and moves on', async () => {
    const onNext = vi.fn()
    render(
      <Pagination page={2} pageSize={10} shown={10} totalCount={25} unit="khóa học" onNext={onNext} />,
    )
    expect(screen.getByText('Hiển thị 11–20 trong 25 khóa học')).toBeInTheDocument()
    expect(screen.getByText('Trang 2 / 3')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Trang trước' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Trang sau' }))
    expect(onNext).toHaveBeenCalledOnce()
  })

  it('blocks both buttons while loading', () => {
    render(
      <Pagination
        page={1}
        pageSize={10}
        shown={0}
        totalCount={0}
        unit="khóa học"
        busy
        onPrevious={() => {}}
        onNext={() => {}}
      />,
    )
    expect(screen.getByText('Không còn khóa học ở trang này')).toBeInTheDocument()
    for (const button of screen.getAllByRole('button')) expect(button).toBeDisabled()
  })
})

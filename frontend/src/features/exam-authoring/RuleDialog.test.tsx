import { fireEvent, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'

import { newRule } from './paper'
import { RuleDialog } from './RuleDialog'

const sources = [{ id: 't1', name: 'Mật khẩu', easy: 2, medium: 1, hard: 0 }]
const add = () => fireEvent.click(screen.getByRole('button', { name: 'Thêm quy tắc' }))

it('adds a rule once it is complete', () => {
  const onAdd = vi.fn()
  render(<RuleDialog sources={sources} rules={[]} onAdd={onAdd} onClose={vi.fn()} />)
  add()
  expect(screen.getByText('Chọn topic.')).toBeInTheDocument()
  expect(onAdd).not.toHaveBeenCalled()

  fireEvent.change(screen.getByLabelText('Topic'), { target: { value: 't1' } })
  expect(screen.getByText('Có 3 câu để bốc.')).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText('Độ khó'), { target: { value: 'EASY' } })
  fireEvent.change(screen.getByLabelText('Số câu'), { target: { value: '2' } })
  add()
  expect(onAdd).toHaveBeenCalledWith(
    expect.objectContaining({
      topicId: 't1',
      topicName: 'Mật khẩu',
      difficulty: 'EASY',
      count: '2',
      points: '1',
    }),
  )
})

it('refuses a second rule for the same topic and difficulty', () => {
  const onAdd = vi.fn()
  const rules = [{ ...newRule(), topicId: 't1', topicName: 'Mật khẩu' }]
  render(<RuleDialog sources={sources} rules={rules} onAdd={onAdd} onClose={vi.fn()} />)
  fireEvent.change(screen.getByLabelText('Topic'), { target: { value: 't1' } })
  add()
  expect(screen.getByText(/Đã có quy tắc cho topic và độ khó này/)).toBeInTheDocument()
  expect(onAdd).not.toHaveBeenCalled()
})

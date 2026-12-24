import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { MarqueeText } from './MarqueeText'

/** jsdom lays nothing out: the text is textWidth wide in a box of 100 px. */
function layout(textWidth: number, reducedMotion = false) {
  vi.spyOn(Element.prototype, 'scrollWidth', 'get').mockReturnValue(textWidth)
  vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(100)
  vi.stubGlobal('matchMedia', () => ({ matches: reducedMotion }))
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('MarqueeText', () => {
  it('runs a cut text by the hidden part while the pointer is on it', () => {
    layout(260)
    render(<MarqueeText text="Một tên bài rất dài" />)
    const text = screen.getByText('Một tên bài rất dài')
    expect(text).not.toHaveClass('marquee')

    fireEvent.mouseEnter(text.parentElement!)
    expect(text).toHaveClass('marquee')
    expect(text.style.getPropertyValue('--marquee-shift')).toBe('-160px')

    fireEvent.mouseLeave(text.parentElement!)
    expect(text).not.toHaveClass('marquee')
  })

  it('leaves a text that fits alone', () => {
    layout(80)
    render(<MarqueeText text="Ngắn" />)
    fireEvent.mouseEnter(screen.getByText('Ngắn').parentElement!)
    expect(screen.getByText('Ngắn')).not.toHaveClass('marquee')
  })

  it('shows a tooltip instead to who prefers less motion', () => {
    layout(260, true)
    render(<MarqueeText text="Dài" />)
    fireEvent.mouseEnter(screen.getByText('Dài').parentElement!)
    expect(screen.getByText('Dài')).not.toHaveClass('marquee')
    expect(screen.getByTitle('Dài')).toBeInTheDocument()
  })
})

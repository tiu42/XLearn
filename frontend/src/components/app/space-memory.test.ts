import { beforeEach, describe, expect, it, vi } from 'vitest'

/** A fresh copy of the module, as after loading the page. */
async function load() {
  vi.resetModules()
  return import('./space-memory')
}

describe('isOpeningApp', () => {
  beforeEach(() => sessionStorage.clear())

  it('is true in a new tab', async () => {
    expect((await load()).isOpeningApp()).toBe(true)
  })

  it('is false when switching space inside the app', async () => {
    const memory = await load()
    memory.rememberSpace('teach')
    expect(memory.isOpeningApp()).toBe(false)
  })

  it('is false after reloading a tab of the Learning space', async () => {
    ;(await load()).rememberSpace('learn')
    expect((await load()).isOpeningApp()).toBe(false)
  })

  it('is true when "/" is loaded in a tab of another space', async () => {
    ;(await load()).rememberSpace('teach')
    expect((await load()).isOpeningApp()).toBe(true)
  })
})

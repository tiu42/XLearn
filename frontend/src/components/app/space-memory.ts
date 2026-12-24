import type { Space } from './spaces'

const KEY = 'xl_space'

/** Whether a page of some space has been shown since the app was loaded. */
let entered = false

export function rememberSpace(space: Space): void {
  entered = true
  sessionStorage.setItem(KEY, space)
}

/**
 * "/" is both the address of the app and the home of the Learning space. Opening the app there
 * goes to the space of the user's highest role; switching to the Learning space, or reloading a
 * tab that was in it, stays.
 */
export function isOpeningApp(): boolean {
  return !entered && sessionStorage.getItem(KEY) !== 'learn'
}

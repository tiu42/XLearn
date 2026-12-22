/** The create page tells the user's page that the account was just made. */
declare module '@tanstack/react-router' {
  interface HistoryState {
    userCreated?: boolean
  }
}

export {}

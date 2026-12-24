declare module '@tanstack/react-router' {
  interface HistoryState {
    /** The exam was created but its cover was not saved. */
    examCoverFailed?: boolean
  }
}

export {}

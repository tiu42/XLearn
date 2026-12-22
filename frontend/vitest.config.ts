import { defineConfig, mergeConfig } from 'vitest/config'

import viteConfig from './vite.config.ts'

// Unit and component tests (Vitest + Testing Library): the app's Vite config (aliases, React),
// in a browser-like DOM. Playwright specs live in e2e/ and run with `pnpm e2e`.
export default defineConfig((env) =>
  mergeConfig(viteConfig(env), {
    test: {
      environment: 'jsdom',
      include: ['src/**/*.test.{ts,tsx}'],
      setupFiles: ['./src/test/setup.ts'],
      restoreMocks: true,
    },
  }),
)

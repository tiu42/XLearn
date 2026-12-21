import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist', 'src/routeTree.gen.ts', 'src/lib/api-client/**/*.generated.*']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
  },
  {
    // Route files export `Route`; shadcn files export variants next to components.
    files: ['src/routes/**/*.tsx', 'src/components/ui/**/*.tsx'],
    rules: { 'react-refresh/only-export-components': 'off' },
  },
  {
    // 10.6: no path from quiz or exam screens to AI (NFR-AI-08).
    files: ['src/features/exam/**', 'src/features/exam-authoring/**', 'src/features/quiz/**'],
    rules: {
      'no-restricted-imports': [
        'error',
        {
          patterns: [
            {
              group: ['@/features/ai-chat', '@/features/ai-chat/**', '**/ai-chat', '**/ai-chat/**'],
              message: 'Quiz and exam must not import AI chat (10.6, NFR-AI-08).',
            },
          ],
        },
      ],
    },
  },
])

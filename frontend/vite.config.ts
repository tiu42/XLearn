import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import { tanstackRouter } from '@tanstack/router-plugin/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // Core API in dev. Override in frontend/.env.local when 8080 is taken on your machine.
  const coreUrl = loadEnv(mode, process.cwd(), 'XL_').XL_DEV_CORE_URL ?? 'http://localhost:8080'

  return {
    plugins: [
      // Must come before react(): generates src/routeTree.gen.ts from src/routes/.
      tanstackRouter({ target: 'react', autoCodeSplitting: true }),
      react(),
      tailwindcss(),
    ],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },
    server: {
      // Dev only (10.2): the web app knows one base URL, /api/v1 (9.3, Q-29); the ingress
      // routes it to the Core API or the AI Service. Here everything goes to the Core API.
      proxy: {
        '/api/v1': {
          target: coreUrl,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/v1/, ''),
        },
      },
    },
  }
})

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    // Port 3000 on purpose: the backend's FRONTEND_ORIGIN defaults to
    // http://localhost:3000, and that one value drives both CSRF_TRUSTED_ORIGINS
    // and CORS_ALLOWED_ORIGINS. Running on Vite's usual 5173 means every
    // state-changing call fails CSRF.
    port: 3000,
    strictPort: true,
    proxy: {
      // With a proxy the browser thinks the API is same-origin, so the
      // HttpOnly session cookies are set and sent without any CORS dance.
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: false,
      },
      '/sandbox': {
        target: 'http://localhost:8000',
        changeOrigin: false,
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
        changeOrigin: false,
      },
    },
  },
})

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

/** FastAPI'nin sunduğu uçlar; geliştirme sunucusunda proxy ile yönlendirilir. */
const API_PATHS = [
  '/scrape',
  '/analyze',
  '/analyses',
  '/tailor',
  '/applications',
  '/approve-dispatch',
  '/logs',
  '/jobs',
  '/base-cv',
  '/health',
  '/proxy',
  '/sources',
  '/outbox',
  '/seed',
  '/api',
  // Otomasyon: ilan seçimi ve otomatik toplama
  '/select-jobs',
  '/selections',
  '/auto-collect',
  '/diagnostics',
]

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: Object.fromEntries(
      API_PATHS.map((path) => [path, { target: 'http://127.0.0.1:8000', changeOrigin: true }]),
    ),
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
})

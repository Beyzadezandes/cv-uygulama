import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

/** FastAPI'nin sunduğu uçlar; geliştirme sunucusunda proxy ile yönlendirilir. */
const API_PATHS = [
  '/inbox',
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
  '/select-jobs',
  '/selections',
  '/auto-collect',
  '/email-digest',
  '/generated-cvs',
  '/admin',
  '/notifications',
  '/auth',
]

export default defineConfig({
  plugins: [react()],
  server: {
    // Yalnızca bu bilgisayardan erişilebilir (CV ve ayarlar yerel ağa açılmaz).
    host: '127.0.0.1',
    port: 5173,
    // Port doluysa başka porta kaymaz: API yalnızca 5173'ten gelen isteklere izin verir.
    strictPort: true,
    proxy: Object.fromEntries(
      API_PATHS.map((path) => [path, { target: 'http://127.0.0.1:8000', changeOrigin: true, xfwd: true }]),
    ),
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
})

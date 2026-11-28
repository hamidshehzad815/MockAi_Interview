import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The built files are served by the Python server. During development, `npm run dev`
// serves the screens on port 5173 and passes /api calls to the Python server.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: { outDir: 'dist', sourcemap: false },
})

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: { '/api': 'http://localhost:8001' } },
  optimizeDeps: {
    include: ['fp-ts/es6/Either', 'fp-ts/es6/function'],
  },
  build: {
    // The shared lazy vendor chunk (molstar ~3MB + rdkit/plotly) is large,
    // but it is NOT preloaded — it only loads when a route that needs it
    // (Analysis structure tab) is navigated to. Warning expected.
    chunkSizeWarningLimit: 5000,
  },
})

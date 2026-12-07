import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    // The Django API runs on :8000 in development; in production both share one origin.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: {
    // maplibre-gl alone is ~1.1 MB minified (300 KB gzipped); that's expected.
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        // MapLibre is large and changes rarely; keep it in its own cacheable chunk.
        manualChunks: (id) => (id.includes('maplibre-gl') ? 'maplibre' : undefined),
      },
    },
  },
})

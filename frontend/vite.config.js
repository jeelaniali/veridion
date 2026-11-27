import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Override with VERIDION_API=http://host:port for a backend elsewhere.
const API = process.env.VERIDION_API || 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: API, changeOrigin: true },
    },
  },
  preview: {
    proxy: {
      '/api': { target: API, changeOrigin: true },
    },
  },
});

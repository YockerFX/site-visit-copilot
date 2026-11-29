import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// Strip the leading "/" that URL.pathname prepends before Windows drive letters (e.g. "/C:/..."),
// avoiding a node:url import because @types/node is not in backoffice devDependencies.
const srcDir = decodeURIComponent(new URL('./src', import.meta.url).pathname).replace(
  /^\/([A-Za-z]:\/)/,
  '$1',
)

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': srcDir,
    },
  },
  server: {
    port: 5173,
    host: '127.0.0.1',
  },
})

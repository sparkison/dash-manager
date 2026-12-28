import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The admin page with `npm run dev`, the public one with `npm run dev:public`. They can run at the same time, so
// each has its own port and cache. App.tsx links between them.
const isPublic = !!process.env.DASH_API

export default defineConfig({
  cacheDir: isPublic ? "node_modules/.vite-public" : undefined,
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: {
    port: isPublic ? 7410 : 7411,
    strictPort: true,
    // keeps the page's own address on requests: the admin server refuses ones that seem to come from another website
    proxy: { "/api": { target: process.env.DASH_API ?? "http://localhost:7401", changeOrigin: false } },
  },
})

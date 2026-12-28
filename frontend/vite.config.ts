import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The admin page by default. For the public one: DASH_API=http://localhost:7400 npm run dev
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  // keeps the page's own address on requests: the admin server refuses ones that seem to come from another website
  server: { proxy: { "/api": { target: process.env.DASH_API ?? "http://localhost:7401", changeOrigin: false } } },
})

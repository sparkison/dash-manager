import { execFileSync } from "node:child_process"
import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The admin page with `npm run dev`, the public one with `npm run dev:public`. They can run at the same time, so
// each has its own port and cache. App.tsx links between them.
const isPublic = !!process.env.DASH_API

/** Given by the release and the Docker build, which has no Git history to ask. */
function version() {
  if (process.env.APP_VERSION) return process.env.APP_VERSION
  try {
    return execFileSync("git", ["describe", "--tags", "--always", "--dirty"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim()
  } catch {
    return "dev"
  }
}

export default defineConfig({
  define: { __APP_VERSION__: JSON.stringify(version()) },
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

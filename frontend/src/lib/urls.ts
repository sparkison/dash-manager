import type { Session } from "@/lib/api"

/** In development each page has its own server: see vite.config.ts */
const devUrl = (port: number) => (import.meta.env.DEV ? `http://${location.hostname}:${port}` : undefined)

/** Where the other page is. The public one doesn't know the admin one's address away from home. */
export const publicUrl = (s?: Session) => (s?.admin ? (devUrl(7410) ?? s.public_url) : undefined)
export const adminUrl = (s?: Session) => (s?.admin_url ? (devUrl(7411) ?? s.admin_url) : undefined)

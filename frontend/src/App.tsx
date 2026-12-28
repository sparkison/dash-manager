import { useMutation, useQueryClient } from "@tanstack/react-query"
import { LayoutDashboard, LogOut, Moon, Settings2, Sun } from "lucide-react"
import { useEffect } from "react"

import { DashboardsView } from "@/components/dashboards-view"
import { Footer } from "@/components/footer"
import { LogInForm } from "@/components/log-in-form"
import { ManageView } from "@/components/manage-view"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { useSession } from "@/hooks/use-data"
import { useSharedTheme } from "@/hooks/use-shared-theme"
import { api } from "@/lib/api"

/** In development each page has its own server: see vite.config.ts */
const devUrl = (port: number) => (import.meta.env.DEV ? `http://${location.hostname}:${port}` : undefined)

/** The same page on both ports: the server says whether this is the admin one. */
export default function App() {
  const { data: session, error } = useSession()
  const { isDark, toggle } = useSharedTheme()
  const qc = useQueryClient()
  const logOut = useMutation({
    mutationFn: api.logOut,
    onSuccess: (s) => {
      qc.removeQueries({ queryKey: ["manager"] })
      qc.setQueryData(["session"], s)
    },
  })
  const publicUrl = session?.admin ? (devUrl(7410) ?? session.public_url) : undefined
  // nothing until it's known, instead of the usual name for a moment
  const name = session || error ? session?.title || "Dashboards" : ""
  const title = session?.admin ? `${name} admin` : name
  useEffect(() => {
    if (title) document.title = title
  }, [title])

  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/80 pt-[env(safe-area-inset-top)] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-screen-2xl items-center gap-2 px-4">
          <div className="flex min-w-0 flex-1 items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="size-7" /> <span className="truncate">{name}</span>
            {session?.admin && <Badge variant="secondary">Admin</Badge>}
          </div>
          {publicUrl && (
            <Button variant="ghost" size="sm" asChild>
              <a href={publicUrl}>
                <LayoutDashboard /> View dashboards
              </a>
            </Button>
          )}
          {session?.admin && session.authenticated && (
            <Button variant="ghost" size="sm" onClick={() => logOut.mutate()}>
              <LogOut /> Log out
            </Button>
          )}
          {session?.admin_url && (
            <Button variant="ghost" size="sm" asChild>
              <a href={devUrl(7411) ?? session.admin_url}>
                <Settings2 /> Manage
              </a>
            </Button>
          )}
          <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={toggle}>
            {isDark ? <Sun /> : <Moon />}
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-screen-2xl flex-1 px-3 py-4 sm:px-4 sm:py-6">
        {error && !session && (
          <p role="alert" className="p-12 text-center text-muted-foreground">
            Couldn’t reach the server: {error.message}
          </p>
        )}
        {session && (!session.admin ? <DashboardsView /> : session.authenticated ? <ManageView /> : <LogInForm />)}
      </main>
      <Footer />
    </div>
  )
}

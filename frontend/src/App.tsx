import { useMutation, useQueryClient } from "@tanstack/react-query"
import { LogOut, Moon, Sun } from "lucide-react"
import { useTheme } from "next-themes"
import { useEffect } from "react"

import { DashboardsView } from "@/components/dashboards-view"
import { Footer } from "@/components/footer"
import { LogInForm } from "@/components/log-in-form"
import { ManageView } from "@/components/manage-view"
import { Button } from "@/components/ui/button"
import { useSession } from "@/hooks/use-data"
import { api } from "@/lib/api"

/** The same page on both ports: the server says whether this is the admin one. */
export default function App() {
  const { data: session, error } = useSession()
  const { resolvedTheme, setTheme } = useTheme()
  const qc = useQueryClient()
  const logOut = useMutation({
    mutationFn: api.logOut,
    onSuccess: (s) => {
      qc.removeQueries({ queryKey: ["manager"] })
      qc.setQueryData(["session"], s)
    },
  })
  const title = session?.admin ? "dash-manager" : "Dashboards"
  useEffect(() => {
    document.title = title
  }, [title])

  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/80 pt-[env(safe-area-inset-top)] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-screen-xl items-center gap-2 px-4">
          <div className="flex flex-1 items-center gap-2 font-semibold">
            <img src="/favicon.svg" alt="" className="size-7" /> {title}
          </div>
          {session?.admin && session.authenticated && (
            <Button variant="ghost" size="sm" onClick={() => logOut.mutate()}>
              <LogOut /> Log out
            </Button>
          )}
          <Button variant="ghost" size="icon" aria-label="Toggle theme" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>
            {resolvedTheme === "dark" ? <Sun /> : <Moon />}
          </Button>
        </div>
      </header>
      <main className="mx-auto w-full max-w-screen-xl flex-1 px-3 py-4 sm:px-4 sm:py-6">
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

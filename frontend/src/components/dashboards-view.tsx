import { ArrowUpRight, CircleAlert, Info, X } from "lucide-react"

import { CalendarCard } from "@/components/calendar-card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { WeatherCard } from "@/components/weather-card"
import { useDashboards } from "@/hooks/use-data"
import { useDismissed } from "@/hooks/use-dismissed"
import { type Dashboard, iconUrl } from "@/lib/api"
import { ago } from "@/lib/format"
import { cn } from "@/lib/utils"

/** The public page: the weather, every dashboard with a link that works at home, and what's up with them. */
export function DashboardsView() {
  const { data, error } = useDashboards()
  if (error && !data)
    return (
      <p role="alert" className="p-12 text-center text-muted-foreground">
        Couldn’t load the dashboards: {error.message}
      </p>
    )
  if (!data) return <Skeleton className="h-32 rounded-xl" />
  return (
    <div className="flex flex-col gap-6">
      <WeatherCard />
      {data.length ? (
        <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {data.map((d) => (
            <li key={d.id}>
              <DashboardCard app={d} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="p-12 text-center text-muted-foreground">No dashboards are running yet.</p>
      )}
      <CalendarCard />
      {/* side by side, or full width when there's only one */}
      <div className="flex flex-col items-start gap-6 *:w-full lg:flex-row lg:*:min-w-0 lg:*:flex-1">
        <Notices apps={data} />
        <RecentList apps={data} />
      </div>
      {data.length > 0 && <p className="text-sm text-muted-foreground">Dashboards open only on the home network.</p>}
    </div>
  )
}

function DashboardCard({ app }: { app: Dashboard }) {
  return (
    <a
      href={app.url}
      target="_blank"
      rel="noopener"
      className="group relative isolate flex h-full flex-col gap-5 overflow-hidden rounded-xl border bg-card p-5 shadow-sm transition-[border-color,box-shadow,translate] duration-200 outline-none hover:border-ring hover:shadow-lg focus-visible:ring-3 focus-visible:ring-ring/50 motion-safe:hover:-translate-y-0.5"
    >
      {/* the logo again, blurred into a glow, so every app brings its own color */}
      <img
        src={iconUrl(app)}
        alt=""
        className={cn(
          "pointer-events-none absolute -top-20 -left-16 -z-10 size-64 max-w-none opacity-20 blur-3xl brightness-150 saturate-200 dark:brightness-100 transition-opacity duration-200 group-hover:opacity-35 dark:opacity-25 dark:group-hover:opacity-40",
          !app.online && "grayscale",
        )}
      />
      <span className="flex items-center gap-4">
        <img
          src={iconUrl(app)}
          alt=""
          className="size-16 shrink-0 drop-shadow-md transition-transform duration-200 motion-safe:group-hover:scale-105"
        />
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="flex items-center gap-1 text-lg leading-snug font-semibold">
            {app.name}
            <ArrowUpRight className="size-4 text-muted-foreground transition-colors group-hover:text-foreground" />
          </span>
          <span className="text-sm text-muted-foreground">{app.description}</span>
        </span>
      </span>
      {app.stats.length > 0 && (
        <span className={cn("grid grid-cols-2 gap-x-4 gap-y-3 border-t border-foreground/10 pt-4", !app.online && "opacity-60")}>
          {app.stats.map((s) => (
            <span key={s.label} className="flex min-w-0 flex-col">
              <span className="truncate text-xs text-muted-foreground">{s.label}</span>
              <span className="text-lg leading-snug font-semibold break-words">{s.value}</span>
            </span>
          ))}
        </span>
      )}
      <span className="mt-auto flex items-center justify-between gap-3">
        <Status app={app} />
        <span className="truncate text-xs text-muted-foreground tabular-nums" title={`Version ${app.version}`}>
          {app.version}
        </span>
      </span>
    </a>
  )
}

/** Brighter than the theme's own colors, so it can be read at a glance. Only a running app pulses. */
function Status({ app }: { app: Dashboard }) {
  return (
    <span
      className={cn(
        "flex shrink-0 items-center gap-2 rounded-full px-2.5 py-1 text-xs font-medium",
        app.online
          ? "bg-emerald-500/15 text-emerald-800 dark:text-emerald-300"
          : "bg-red-500/15 text-red-800 dark:text-red-300",
      )}
    >
      <span className="relative flex size-2.5">
        {app.online && <span className="absolute inset-0 animate-ping rounded-full bg-emerald-500 opacity-75 motion-reduce:hidden dark:bg-emerald-400" />}
        <span className={cn("relative size-2.5 rounded-full", app.online ? "bg-emerald-500 dark:bg-emerald-400" : "bg-red-500")} />
      </span>
      {app.online ? "Online" : `Offline${app.as_of ? `, last seen ${ago(app.as_of)}` : ""}`}
    </span>
  )
}

function Notices({ apps }: { apps: Dashboard[] }) {
  const [dismissed, dismiss] = useDismissed()
  const notices = apps
    .flatMap((app) => app.notices.map((n) => ({ ...n, app, key: `${app.id}:${n.id}` })))
    .filter((n) => !dismissed.has(n.key))
    .sort((a, b) => Number(b.level === "warning") - Number(a.level === "warning"))
  if (!notices.length) return null
  return (
    <section aria-label="Worth a look" className="rounded-xl border bg-card">
      <h2 className="px-5 pt-4 pb-2 font-semibold">Worth a look</h2>
      <ul className="divide-y">
        {notices.map((n) => {
          const Icon = n.level === "warning" ? CircleAlert : Info
          return (
            <li key={n.key} className="flex items-center gap-3 py-2 pr-3 pl-5 text-sm">
              <Icon className={cn("size-4 shrink-0", n.level === "warning" ? "text-destructive" : "text-muted-foreground")} aria-label={n.level === "warning" ? "Warning" : "Note"} />
              <span className="min-w-0 flex-1 break-words">
                <span className="text-muted-foreground">{n.app.name}:</span> {n.text}
              </span>
              <Button variant="ghost" size="icon-sm" aria-label={`Dismiss: ${n.text}`} onClick={() => dismiss(n.key)}>
                <X />
              </Button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function RecentList({ apps }: { apps: Dashboard[] }) {
  const recent = apps
    .flatMap((app) => app.recent.map((r, i) => ({ ...r, app, key: `${app.id}:${r.at}:${i}` })))
    .sort((a, b) => b.at - a.at)
    .slice(0, 8)
  if (!recent.length) return null
  return (
    <section aria-label="Lately" className="rounded-xl border bg-card">
      <h2 className="px-5 pt-4 pb-2 font-semibold">Lately</h2>
      <ul className="divide-y">
        {recent.map((r) => (
          <li key={r.key} className="flex items-center gap-3 px-5 py-2 text-sm">
            <img src={iconUrl(r.app)} alt={r.app.name} className="size-5 shrink-0" />
            <span className="min-w-0 flex-1 break-words">{r.text}</span>
            <time dateTime={new Date(r.at * 1000).toISOString()} className="shrink-0 text-xs text-muted-foreground">
              {ago(r.at)}
            </time>
          </li>
        ))}
      </ul>
    </section>
  )
}

import { ArrowUpRight, ChevronDown, CircleAlert, Eye, EyeOff, Info, X } from "lucide-react"
import { type CSSProperties, useState } from "react"

import { CalendarCard } from "@/components/calendar-card"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { WeatherCard } from "@/components/weather-card"
import { useDashboards } from "@/hooks/use-data"
import { useDismissed } from "@/hooks/use-dismissed"
import { type Dashboard, iconUrl, type Stat } from "@/lib/api"
import { ago } from "@/lib/format"
import { spans } from "@/lib/layout"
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
  const widths = data.map((d) => d.width ?? "normal")
  const [wide, narrow] = [spans(widths), spans(widths, true)]
  return (
    <div className="flex flex-col gap-6">
      <WeatherCard />
      {data.length ? (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-12">
          {data.map((d, i) => (
            <li
              key={d.id}
              className="min-w-0 sm:[grid-column:span_var(--narrow)] lg:[grid-column:span_var(--wide)]"
              style={{ "--narrow": narrow[i], "--wide": wide[i] } as CSSProperties}
            >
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
      {data.some((d) => !d.url) && (
        <p className="text-sm text-muted-foreground">{data.some((d) => d.url) ? "Those without an arrow open" : "Dashboards open"} only on the home network.</p>
      )}
    </div>
  )
}

const GLOW = "pointer-events-none absolute -top-20 -left-16 -z-10 size-64 max-w-none blur-3xl transition-opacity duration-200"

function DashboardCard({ app }: { app: Dashboard }) {
  return (
    <div
      className={cn(
        "group relative isolate flex h-full flex-col gap-5 overflow-hidden rounded-xl border bg-card p-5 shadow-sm transition-[border-color,box-shadow,translate] duration-200 has-[a:focus-visible]:ring-3 has-[a:focus-visible]:ring-ring/50",
        app.url && "hover:border-(--glow) hover:shadow-lg motion-safe:hover:-translate-y-0.5",
      )}
      style={{ "--glow": (app.online && app.color) || "var(--ring)" } as React.CSSProperties}
    >
      {app.color ? (
        <span aria-hidden className={cn(GLOW, "rounded-full bg-(--glow) opacity-25 group-hover:opacity-40 dark:opacity-30 dark:group-hover:opacity-45", !app.online && "grayscale")} />
      ) : (
        // the logo again, blurred, so every app brings its own color
        <img
          src={iconUrl(app)}
          alt=""
          className={cn(GLOW, "opacity-20 brightness-150 saturate-200 group-hover:opacity-35 dark:opacity-25 dark:brightness-100 dark:group-hover:opacity-40", !app.online && "grayscale")}
        />
      )}
      <span className="flex items-center gap-4">
        <img
          src={iconUrl(app)}
          alt=""
          className="size-16 shrink-0 rounded-[22%] object-cover drop-shadow-md transition-transform duration-200 motion-safe:group-hover:scale-105"
        />
        <span className="flex min-w-0 flex-1 flex-col gap-1">
          {/* the link covers the whole card, except for what's lifted above it */}
          {app.url ? (
            <a href={app.url} target="_blank" rel="noopener" className="flex items-center gap-1 text-lg leading-snug font-semibold outline-none after:absolute after:inset-0">
              {app.name}
              <ArrowUpRight className="size-4 text-muted-foreground transition-colors group-hover:text-foreground" />
            </a>
          ) : (
            <span className="text-lg leading-snug font-semibold">{app.name}</span>
          )}
          <span className="text-sm text-muted-foreground">{app.description}</span>
        </span>
      </span>
      {app.stats.length > 0 && (
        <span className={cn("flex gap-x-4 gap-y-3 border-t border-foreground/10 pt-4", app.stats.length > 4 && "flex-wrap", !app.online && "opacity-60")}>
          {app.stats.map((s) => (
            <StatValue key={s.label} stat={s} />
          ))}
        </span>
      )}
      <span className="mt-auto flex items-center justify-between gap-3">
        <Status app={app} />
        {app.version && (
          <span className="truncate text-xs text-muted-foreground tabular-nums" title={`Version ${app.version}`}>
            {app.version}
          </span>
        )}
      </span>
    </div>
  )
}

function StatValue({ stat }: { stat: Stat }) {
  const [shown, setShown] = useState(false)
  const Icon = shown ? EyeOff : Eye
  const className = "flex min-w-0 flex-auto flex-col text-left"
  // a long one, like tonight's dinner, gives way before the short ones do
  const style = { flexShrink: stat.value.length > 16 ? 1000 : 1 }
  const value = "truncate text-lg leading-snug font-semibold lg:text-base xl:text-lg"
  if (!stat.hidden)
    return (
      <span className={className} style={style} title={`${stat.label}: ${stat.value}`}>
        <span className="truncate text-xs text-muted-foreground">{stat.label}</span>
        <span className={value}>{stat.value}</span>
      </span>
    )
  return (
    <button
      type="button"
      aria-label={shown ? `${stat.label}: ${stat.value}. Hide` : `Show ${stat.label}`}
      onClick={() => setShown(!shown)}
      style={style}
      className={cn(className, "relative z-10 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50")}
    >
      <span className="flex items-center gap-1 text-xs text-muted-foreground">
        <span className="truncate">{stat.label}</span> <Icon className="size-3 shrink-0" />
      </span>
      <span className={value}>{shown ? stat.value : "••••"}</span>
    </button>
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

/** One row for each app, so a busy one doesn't push the others out. */
function RecentList({ apps }: { apps: Dashboard[] }) {
  const groups = apps
    .filter((app) => app.recent.length)
    .map((app) => ({ app, recent: [...app.recent].sort((a, b) => b.at - a.at) }))
    .sort((a, b) => b.recent[0].at - a.recent[0].at)
  if (!groups.length) return null
  return (
    <section aria-label="Lately" className="overflow-hidden rounded-xl border bg-card">
      <h2 className="px-5 pt-4 pb-2 font-semibold">Lately</h2>
      <ul className="divide-y">
        {groups.map(({ app, recent }) => (
          <RecentGroup key={app.id} app={app} recent={recent} />
        ))}
      </ul>
    </section>
  )
}

/** The newest, and the rest once it's selected. */
function RecentGroup({ app, recent: [newest, ...rest] }: { app: Dashboard; recent: Dashboard["recent"] }) {
  const [open, setOpen] = useState(false)
  const row = "flex w-full items-center gap-3 px-5 py-2.5 text-left text-sm"
  const content = (
    <>
      <img src={iconUrl(app)} alt="" className="size-7 shrink-0 rounded-[22%] object-cover" />
      <span className="min-w-0 flex-1">
        <span className="block text-xs text-muted-foreground">{app.name}</span>
        <span className="block break-words">{newest.text}</span>
      </span>
      <When at={newest.at} />
    </>
  )
  if (!rest.length)
    return (
      <li className={row}>
        {content}
        <span className="w-10 shrink-0" />
      </li>
    )
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={cn(row, "outline-none transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset")}
      >
        {content}
        <span className="flex w-10 shrink-0 items-center justify-end gap-1 text-xs text-muted-foreground tabular-nums">
          <span aria-hidden>+{rest.length}</span>
          <span className="sr-only">{rest.length} more</span>
          <ChevronDown className={cn("size-4 transition-transform motion-reduce:transition-none", open && "rotate-180")} aria-hidden />
        </span>
      </button>
      {open && (
        // focusable, so the keyboard can scroll it too
        <ul tabIndex={0} aria-label={`Earlier from ${app.name}`} className="max-h-60 overflow-y-auto pb-2 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset">
          {rest.map((r, i) => (
            <li key={`${r.at}:${i}`} className="flex items-center gap-3 py-1.5 pr-5 pl-15 text-sm">
              <span className="min-w-0 flex-1 break-words">{r.text}</span>
              <When at={r.at} />
              <span className="w-10 shrink-0 max-sm:hidden" />
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

function When({ at }: { at: number }) {
  return (
    <time dateTime={new Date(at * 1000).toISOString()} className="shrink-0 text-xs text-muted-foreground">
      {ago(at)}
    </time>
  )
}

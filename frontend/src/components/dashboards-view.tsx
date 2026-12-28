import { ArrowUpRight } from "lucide-react"

import { Skeleton } from "@/components/ui/skeleton"
import { useDashboards } from "@/hooks/use-data"
import { iconUrl } from "@/lib/api"
import { cn } from "@/lib/utils"

/** The public page: every dashboard, whether it's up, and a link that works at home. */
export function DashboardsView() {
  const { data, error } = useDashboards()
  if (error && !data)
    return (
      <p role="alert" className="p-12 text-center text-muted-foreground">
        Couldn’t load the dashboards: {error.message}
      </p>
    )
  if (!data) return <Skeleton className="h-32 rounded-xl" />
  if (!data.length) return <p className="p-12 text-center text-muted-foreground">No dashboards are running yet.</p>
  return (
    <div className="flex flex-col gap-4">
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.map((d) => (
          <li key={d.id}>
            <a
              href={d.url}
              className="group flex h-full items-start gap-4 rounded-xl border bg-card p-5 transition-colors outline-none hover:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <img src={iconUrl(d)} alt="" className="size-12 shrink-0" />
              <span className="flex min-w-0 flex-1 flex-col gap-1">
                <span className="flex items-center gap-1 font-semibold">
                  {d.name}
                  <ArrowUpRight className="size-4 text-muted-foreground transition-colors group-hover:text-foreground" />
                </span>
                <span className="text-sm text-muted-foreground">{d.description}</span>
                <span className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                  <span className={cn("size-2 rounded-full", d.online ? "bg-chart-1" : "bg-destructive")} />
                  {d.online ? "Online" : "Offline"}
                </span>
              </span>
            </a>
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted-foreground">Dashboards open only on the home network.</p>
    </div>
  )
}

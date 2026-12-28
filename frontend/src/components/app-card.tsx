import { useSortable } from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { useQuery } from "@tanstack/react-query"
import { CircleArrowUp, GripVertical, Play, RotateCw, ScrollText, Settings2, Square } from "lucide-react"
import { useState } from "react"

import { ConfigDialog } from "@/components/config-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { useChange } from "@/hooks/use-data"
import { api, iconUrl, type ManagedApp, type Manager } from "@/lib/api"
import { cn } from "@/lib/utils"

const STATES = {
  running: { label: "Running", variant: "secondary" },
  starting: { label: "Starting", variant: "outline" },
  failed: { label: "Not running", variant: "destructive" },
  stopped: { label: "Stopped", variant: "outline" },
} as const

export function AppCard({ app, busy, manager }: { app: ManagedApp; busy: boolean; manager: Manager }) {
  const [open, setOpen] = useState<"settings" | "log" | null>(null)
  const control = useChange(api.control)
  const update = useChange(api.update)
  const waiting = busy || control.isPending || update.isPending
  const state = STATES[app.state]
  const drag = useSortable({ id: app.id })
  const url = `http://${manager.lan_host || location.hostname}:${app.port}`

  return (
    <Card
      ref={drag.setNodeRef}
      style={{ transform: CSS.Translate.toString(drag.transform), transition: drag.transition }}
      className={cn(drag.isDragging && "relative z-10 shadow-lg ring-2 ring-ring")}
    >
      <CardContent className="flex flex-wrap items-center gap-4">
        {manager.apps.length > 1 && (
          <Button
            ref={drag.setActivatorNodeRef}
            variant="ghost"
            size="icon-sm"
            className="-mx-2 cursor-grab touch-none text-muted-foreground active:cursor-grabbing"
            {...drag.attributes}
            {...drag.listeners}
            aria-label={`Move ${app.name}`}
          >
            <GripVertical />
          </Button>
        )}
        <img src={iconUrl(app)} alt="" className="size-10" />
        <div className="flex min-w-48 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{app.name}</h2>
            <Badge variant={state.variant}>{state.label}</Badge>
            <Badge variant="outline" className="tabular-nums" title="Installed version">
              {app.version}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            <a href={url} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
              port {app.port}
            </a>
            {!app.repo && " · installed from a file"}
          </p>
          {app.error && <p className="text-sm break-words text-destructive">{app.error}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {app.update && (
            <Button size="sm" disabled={waiting} onClick={() => update.mutate(app.id)}>
              <CircleArrowUp /> Update to {app.update.version}
            </Button>
          )}
          {app.enabled ? (
            <>
              <Button variant="outline" size="sm" disabled={waiting} onClick={() => control.mutate({ id: app.id, action: "restart" })}>
                <RotateCw /> Restart
              </Button>
              <Button variant="outline" size="sm" disabled={waiting} onClick={() => control.mutate({ id: app.id, action: "stop" })}>
                <Square /> Stop
              </Button>
            </>
          ) : (
            <Button variant="outline" size="sm" disabled={waiting} onClick={() => control.mutate({ id: app.id, action: "start" })}>
              <Play /> Start
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => setOpen("log")}>
            <ScrollText /> Log
          </Button>
          <Button variant="outline" size="sm" onClick={() => setOpen("settings")}>
            <Settings2 /> Settings
          </Button>
        </div>
      </CardContent>
      {open === "settings" && <ConfigDialog app={app} busy={busy} manager={manager} onClose={() => setOpen(null)} />}
      {open === "log" && <LogDialog app={app} onClose={() => setOpen(null)} />}
    </Card>
  )
}

function LogDialog({ app, onClose }: { app: ManagedApp; onClose: () => void }) {
  const { data } = useQuery({ queryKey: ["log", app.id], queryFn: () => api.log(app.id), refetchInterval: 3000 })
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{app.name} log</DialogTitle>
          <DialogDescription>The latest lines, since dash-manager started.</DialogDescription>
        </DialogHeader>
        <pre className="max-h-[60vh] overflow-auto rounded-md bg-muted p-3 text-xs whitespace-pre-wrap">
          {data?.lines.join("\n") || "Nothing yet."}
        </pre>
      </DialogContent>
    </Dialog>
  )
}

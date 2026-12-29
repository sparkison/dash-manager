import { closestCenter, DndContext, type DragEndEvent, KeyboardSensor, type Modifier, PointerSensor, useSensor, useSensors } from "@dnd-kit/core"
import { arrayMove, SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from "@dnd-kit/sortable"
import { useQueryClient } from "@tanstack/react-query"
import { CircleAlert, FileUp, Link2, Loader2, RefreshCw } from "lucide-react"
import { useRef, useState } from "react"
import { toast } from "sonner"

import { AccessCard } from "@/components/access-card"
import { AppCard } from "@/components/app-card"
import { CalendarsCard } from "@/components/calendars-card"
import { PlaceCard } from "@/components/place-card"
import { ServiceCard } from "@/components/service-card"
import { ServiceDialog } from "@/components/service-dialog"
import { SettingsCard } from "@/components/settings-card"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { useChange, useManager } from "@/hooks/use-data"
import { api, type Job, type Manager } from "@/lib/api"

export function ManageView() {
  const { data, error } = useManager()
  const check = useChange(api.checkUpdates, ({ problems }) =>
    problems.length ? toast.error(problems.join("\n")) : toast.success("Checked for updates"),
  )
  if (!data)
    return error ? (
      <p role="alert" className="p-12 text-center text-muted-foreground">
        Couldn’t load the apps: {error.message}
      </p>
    ) : (
      <Skeleton className="h-64 rounded-xl" />
    )
  const busy = !!data.job?.running

  return (
    <div className="flex flex-col gap-6">
      {data.job && <JobStatus key={data.job.id} job={data.job} />}
      <section className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-4">
          <h1 className="text-lg font-semibold">Apps and services</h1>
          {data.apps.some((a) => a.repo) && (
            <Button variant="outline" size="sm" disabled={check.isPending} onClick={() => check.mutate(undefined)}>
              <RefreshCw className={check.isPending ? "animate-spin" : ""} /> Check for updates
            </Button>
          )}
        </div>
        <AppList manager={data} busy={busy} />
        {!data.apps.length && !data.services?.length && <p className="text-muted-foreground">Nothing is here yet. Add the first app or service below.</p>}
      </section>
      <div className="grid items-start gap-6 md:grid-cols-2">
        <div className="flex flex-col gap-6">
          <InstallCard busy={busy} owners={data.owners} />
          <LinkServiceCard />
          <PlaceCard place={data.place} />
          <CalendarsCard manager={data} />
        </div>
        {/* keyed, so the fields follow what was saved */}
        <div className="flex flex-col gap-6">
          <SettingsCard key={`${data.title} ${data.lan_host} ${data.has_shared_password}`} manager={data} busy={busy} />
          {data.access && <AccessCard key={`${data.access.team} ${data.access.audience}`} access={data.access} />}
        </div>
      </div>
    </div>
  )
}

/** Drag one by its handle, or move it with the keyboard: Space, the arrows, Space. */
function AppList({ manager, busy }: { manager: Manager; busy: boolean }) {
  const qc = useQueryClient()
  const save = useChange(api.setOrder)
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const services = manager.services ?? []
  const all = [...manager.apps, ...services].map((i) => i.id)
  const ids = manager.order ?? all

  const drop = async ({ active, over }: DragEndEvent) => {
    const [from, to] = [ids.indexOf(String(active.id)), ids.indexOf(String(over?.id))]
    if (from < 0 || to < 0 || from === to) return
    const next = arrayMove(ids, from, to)
    // shown right away; a refresh that's already on its way would still have the old order
    qc.setQueryData<Manager>(["manager"], (m) => m && { ...m, order: next })
    await qc.cancelQueries({ queryKey: ["manager"] }, { revert: false })
    save.mutate(next)
  }

  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} modifiers={[upAndDown]} onDragEnd={drop}>
      <SortableContext items={ids} strategy={verticalListSortingStrategy}>
        {ids.map((id) => {
          const app = manager.apps.find((a) => a.id === id)
          if (app) return <AppCard key={id} app={app} busy={busy} manager={manager} />
          const service = services.find((s) => s.id === id)
          return service && <ServiceCard key={id} service={service} color={manager.colors?.[service.id]} movable={all.length > 1} />
        })}
      </SortableContext>
    </DndContext>
  )
}

const upAndDown: Modifier = ({ transform }) => ({ ...transform, x: 0 })

function JobStatus({ job }: { job: Job }) {
  const [hidden, setHidden] = useState(false)
  if (hidden || (!job.running && !job.error)) return null
  return (
    <Alert variant={job.error ? "destructive" : "default"} aria-live="polite">
      {job.error ? <CircleAlert /> : <Loader2 className="animate-spin" />}
      <AlertTitle>{job.error ? `${job.title} didn’t work` : job.title}</AlertTitle>
      <AlertDescription>
        <span className="break-words">{job.error ?? `${job.step}…`}</span>
        {job.error && (
          <Button variant="outline" size="sm" className="mt-2" onClick={() => setHidden(true)}>
            Dismiss
          </Button>
        )}
      </AlertDescription>
    </Alert>
  )
}

function LinkServiceCard() {
  const [open, setOpen] = useState(false)
  return (
    <Card>
      <CardHeader>
        <CardTitle>Link a service</CardTitle>
        <CardDescription>Give something that already runs elsewhere a card of its own. Mealie and Audiobookshelf show numbers too.</CardDescription>
      </CardHeader>
      <CardContent>
        <Button variant="outline" onClick={() => setOpen(true)}>
          <Link2 /> Link a service
        </Button>
      </CardContent>
      {open && <ServiceDialog service={null} onClose={() => setOpen(false)} />}
    </Card>
  )
}

function InstallCard({ busy, owners }: { busy: boolean; owners: string[] }) {
  const [repo, setRepo] = useState("")
  const file = useRef<HTMLInputElement>(null)
  const install = useChange(api.install, () => setRepo(""))
  const upload = useChange(api.installFile)
  const waiting = busy || install.isPending || upload.isPending
  return (
    <Card>
      <CardHeader>
        <CardTitle>Add an app</CardTitle>
        <CardDescription>
          Its latest release is downloaded from GitHub. Accounts allowed: {owners.join(", ")}.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            if (repo.trim()) install.mutate(repo)
          }}
        >
          <Input aria-label="GitHub repository" placeholder="https://github.com/sparkison/jarvis" value={repo} onChange={(e) => setRepo(e.target.value)} />
          <Button type="submit" disabled={waiting || !repo.trim()}>
            Install
          </Button>
        </form>
        <input
          ref={file}
          type="file"
          accept=".gz,.tgz"
          className="hidden"
          onChange={(e) => {
            const chosen = e.target.files?.[0]
            if (chosen) upload.mutate(chosen)
            e.target.value = ""
          }}
        />
        <Button variant="outline" className="self-start" disabled={waiting} onClick={() => file.current?.click()}>
          {upload.isPending ? <Loader2 className="animate-spin" /> : <FileUp />} Install from a file
        </Button>
      </CardContent>
    </Card>
  )
}

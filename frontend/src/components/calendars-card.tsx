import { CalendarPlus, CircleAlert, Link2, Loader2, Pencil, Repeat2, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { EventForm } from "@/components/event-form"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useChange, useSession } from "@/hooks/use-data"
import { api, type CalendarColor, type CalendarDetails, type Manager, type Share } from "@/lib/api"
import { COLOR_NAMES, COLORS, dayKey } from "@/lib/calendar"
import { ago } from "@/lib/format"
import { publicUrl } from "@/lib/urls"
import { cn } from "@/lib/utils"

/** What the dashboards page asked for: "?add-event=2026-12-30", or "?event=<id>" to change one */
function asked(): { id: string | null; day: string } | null {
  const query = new URLSearchParams(location.search)
  const [day, id] = [query.get("add-event"), query.get("event")]
  if (id) return { id, day: "" }
  return day !== null ? { id: null, day: /^\d{4}-\d\d-\d\d$/.test(day) ? day : dayKey(new Date()) } : null
}

/** Whose calendars are on the dashboards page, and who sees them there. */
export function CalendarsCard({ manager }: { manager: Manager }) {
  const calendars = manager.calendars ?? []
  const share = manager.calendar_share ?? "home"
  const events = manager.events ?? []
  const { data: session } = useSession()
  const [fromPublic, setFromPublic] = useState(() => !!asked())
  const [event, setEvent] = useState(asked)
  const eventToEdit = event?.id ? events.find((e) => e.id === event.id) : null
  const closeEvent = (done: boolean) => {
    const back = publicUrl(session)
    if (done && fromPublic && back) return location.assign(back)
    if (fromPublic) history.replaceState(null, "", location.pathname)
    setFromPublic(false)
    setEvent(null)
  }
  const [editing, setEditing] = useState<CalendarDetails | "new" | null>(null)
  const saveShare = useChange(api.shareCalendar, () => toast.success("Saved"))
  const free = COLOR_NAMES.find((c) => !calendars.some((x) => x.color === c)) ?? "blue"
  return (
    <Card>
      <CardHeader>
        <CardTitle>Calendar</CardTitle>
        <CardDescription>Everyone’s events together on the dashboards page. Link as many calendars as you like, or add events here. Without either, it isn’t shown.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {calendars.length > 0 && (
          <ul className="divide-y rounded-lg border">
            {calendars.map((c) => (
              <li key={c.id} className="flex items-center gap-3 py-2 pr-2 pl-3 text-sm">
                <span className={cn("size-3 shrink-0 rounded-full", COLORS[c.color].dot)} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{c.name}</span>
                  <span className="block text-xs text-muted-foreground">
                    {c.host}
                    {c.at && `, read ${ago(c.at)}`}
                  </span>
                  {c.error && (
                    <span className="mt-0.5 flex gap-1 text-xs text-destructive">
                      <CircleAlert className="mt-0.5 size-3 shrink-0" /> {c.error}.{c.at && " Showing the events from last time."}
                    </span>
                  )}
                </span>
                <Button variant="ghost" size="icon-sm" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c)}>
                  <Pencil />
                </Button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setEditing("new")}>
            <Link2 /> Link a calendar
          </Button>
          <Button variant="outline" onClick={() => setEvent({ id: null, day: dayKey(new Date()) })}>
            <CalendarPlus /> Add an event
          </Button>
        </div>
        {events.length > 0 && (
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-medium">Added here</h3>
            <ul className="max-h-64 divide-y overflow-y-auto rounded-lg border">
              {events.map((e) => (
                <li key={e.id} className="flex items-center gap-3 py-1.5 pr-2 pl-3 text-sm">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate">{e.title}</span>
                    <span className="flex items-center gap-1 text-xs text-muted-foreground">
                      {new Date(e.all_day ? `${e.start}T00:00` : e.start).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}
                      {e.repeat !== "never" && <Repeat2 className="size-3" aria-label="Repeats" />}
                    </span>
                  </span>
                  <Button variant="ghost" size="icon-sm" aria-label={`Edit ${e.title}`} onClick={() => setEvent({ id: e.id, day: "" })}>
                    <Pencil />
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {(calendars.length > 0 || events.length > 0) && (
          <div className="flex flex-col gap-2">
            <Label htmlFor="calendar-share">Show the calendar</Label>
            <Select value={share} disabled={saveShare.isPending} onValueChange={(v) => saveShare.mutate(v as Share)}>
              <SelectTrigger id="calendar-share" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="home">Only at home</SelectItem>
                <SelectItem value="everywhere">Everywhere, also through the tunnel</SelectItem>
                <SelectItem value="nobody">Off</SelectItem>
              </SelectContent>
            </Select>
            {share === "everywhere" && (
              <p className="text-sm text-muted-foreground">Anyone who can open the public address sees when you’re busy or away. Put a login such as Cloudflare Access in front of it first.</p>
            )}
          </div>
        )}
      </CardContent>
      <Dialog open={!!event && (!event.id || !!eventToEdit)} onOpenChange={(open) => !open && closeEvent(false)}>
        <DialogContent>
          {event && (!event.id || eventToEdit) && (
            <EventForm key={event.id ?? "new"} event={eventToEdit ?? null} day={event.day} calendars={calendars} onDone={() => closeEvent(true)} />
          )}
        </DialogContent>
      </Dialog>
      <Dialog open={!!editing} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent>
          {editing && <CalendarForm key={editing === "new" ? "new" : editing.id} calendar={editing === "new" ? null : editing} free={free} onClose={() => setEditing(null)} />}
        </DialogContent>
      </Dialog>
    </Card>
  )
}

function CalendarForm({ calendar, free, onClose }: { calendar: CalendarDetails | null; free: CalendarColor; onClose: () => void }) {
  const [name, setName] = useState(calendar?.name ?? "")
  const [color, setColor] = useState<CalendarColor>(calendar?.color ?? free)
  const [url, setUrl] = useState("")
  const [sure, setSure] = useState(false)
  const save = useChange(api.saveCalendar, () => {
    toast.success(calendar ? "Saved" : `${name.trim()} is linked`)
    onClose()
  })
  const remove = useChange(api.removeCalendar, onClose)
  const ready = name.trim() && (calendar || url.trim())
  return (
    <form
      className="contents"
      onSubmit={(e) => {
        e.preventDefault()
        if (ready) save.mutate({ id: calendar?.id ?? null, name, color, url })
      }}
    >
      <DialogHeader>
        <DialogTitle>{calendar ? `Edit ${calendar.name}` : "Link a calendar"}</DialogTitle>
        <DialogDescription>Events are only read, never changed.</DialogDescription>
      </DialogHeader>
      <DialogBody>
        <div className="flex flex-col gap-2">
          <Label htmlFor="calendar-name">Name</Label>
          <Input id="calendar-name" placeholder="Whose it is, or Family" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div role="group" aria-label="Color" className="flex flex-wrap gap-2">
          {COLOR_NAMES.map((c) => (
            <button
              key={c}
              type="button"
              aria-label={c}
              aria-pressed={color === c}
              onClick={() => setColor(c)}
              className={cn("size-7 rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50", COLORS[c].dot, color === c && "ring-2 ring-foreground ring-offset-2 ring-offset-background")}
            />
          ))}
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="calendar-url">Secret calendar link</Label>
          <Input
            id="calendar-url"
            autoComplete="off"
            spellCheck={false}
            placeholder={calendar ? "Leave empty to keep the current one" : "https://calendar.google.com/calendar/ical/…/basic.ics"}
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <p className="text-sm text-muted-foreground">
            In Google Calendar on a computer: Settings, the calendar’s name on the left under “Settings for my calendars”, “Integrate calendar”, then “Secret address in iCal format”. iCloud and Outlook links work too.
            Anyone with this link can read the calendar, so it’s kept on the server and not shown again.
          </p>
        </div>
      </DialogBody>
      <DialogFooter>
        {calendar && (
          <Button type="button" variant="destructive" className="sm:mr-auto" disabled={remove.isPending} onClick={() => (sure ? remove.mutate(calendar.id) : setSure(true))}>
            <Trash2 /> {sure ? "Really unlink it" : "Unlink"}
          </Button>
        )}
        <Button type="submit" disabled={!ready || save.isPending}>
          {save.isPending && <Loader2 className="animate-spin" />} {calendar ? "Save" : "Link it"}
        </Button>
      </DialogFooter>
    </form>
  )
}

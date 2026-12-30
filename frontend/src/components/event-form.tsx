import { Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { DatePicker } from "@/components/date-picker"
import { TimePicker } from "@/components/time-picker"
import { Button } from "@/components/ui/button"
import { DialogBody, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { useChange } from "@/hooks/use-data"
import { type AddedEvent, api, type LinkedCalendar, type Repeat } from "@/lib/api"
import { COLORS } from "@/lib/calendar"
import { cn } from "@/lib/utils"

const REPEATS: Record<Repeat, string> = {
  never: "Doesn’t repeat",
  day: "Every day",
  week: "Every week",
  "2weeks": "Every 2 weeks",
  month: "Every month",
  year: "Every year",
}

/** Moves "2026-12-30T18:30" along by as much as `from` moved to `to`. As if in UTC, so no hour goes missing. */
function follow(value: string, from: string, to: string): string {
  const [v, a, b] = [value, from, to].map((t) => Date.parse(`${t}:00Z`))
  return [v, a, b].some(Number.isNaN) ? value : new Date(v + b - a).toISOString().slice(0, 16)
}

/** An event that's kept here, not in anyone's Google calendar. Those can only be read. */
export function EventForm({ event, day, calendars, onDone }: { event: AddedEvent | null; day: string; calendars: LinkedCalendar[]; onDone: () => void }) {
  const [title, setTitle] = useState(event?.title ?? "")
  const [place, setPlace] = useState(event?.location ?? "")
  const [allDay, setAllDay] = useState(event?.all_day ?? false)
  // both with a time, so switching "All day" on and off keeps it
  const [start, setStart] = useState(event ? (event.all_day ? `${event.start}T09:00` : event.start) : `${day}T09:00`)
  const [end, setEnd] = useState(event ? (event.all_day ? `${event.end}T10:00` : event.end) : `${day}T10:00`)
  const [repeat, setRepeat] = useState<Repeat>(event?.repeat ?? "never")
  const [until, setUntil] = useState(event?.until ?? "")
  const [whose, setWhose] = useState(() => (event?.calendars ?? []).filter((id) => calendars.some((c) => c.id === id)))
  const [sure, setSure] = useState(false)
  const save = useChange(api.saveEvent, () => {
    toast.success(event ? "Saved" : "Added")
    onDone()
  })
  const remove = useChange(api.removeEvent, onDone)

  const cut = (t: string) => (allDay ? t.slice(0, 10) : t)
  const problem =
    cut(end) < cut(start)
      ? "It can’t end before it starts."
      : repeat !== "never" && until && until < start.slice(0, 10)
        ? "It can’t stop repeating before it starts."
        : null
  const changeStart = (next: string) => {
    setEnd(follow(end, start, next)) // it stays as long as it was
    setStart(next)
  }
  const when = (label: string, value: string, change: (v: string) => void, after?: string) => (
    <div className="flex flex-col gap-2">
      <Label htmlFor={`event-${label}`}>{label}</Label>
      <div className="flex gap-2">
        <DatePicker id={`event-${label}`} className="flex-1" value={value.slice(0, 10)} min={after?.slice(0, 10)} onChange={(day) => change(`${day}T${value.slice(11)}`)} />
        {!allDay && (
          <TimePicker
            id={`event-${label}-at`}
            label={`${label} at`}
            className="w-28 shrink-0"
            value={value.slice(11)}
            after={after?.slice(0, 10) === value.slice(0, 10) ? after.slice(11) : undefined}
            onChange={(time) => change(`${value.slice(0, 10)}T${time}`)}
          />
        )}
      </div>
    </div>
  )

  return (
    <form
      className="contents"
      onSubmit={(e) => {
        e.preventDefault()
        if (problem || !title.trim()) return
        save.mutate({
          id: event?.id ?? null, title, location: place, all_day: allDay, start: cut(start), end: cut(end),
          timezone: event?.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone,
          repeat, until: (repeat !== "never" && until) || null, calendars: whose,
        })
      }}
    >
      <DialogHeader>
        <DialogTitle>{event ? "Edit event" : "Add an event"}</DialogTitle>
        <DialogDescription>
          {event && event.repeat !== "never" ? "Changes every time it repeats." : "Only for this calendar. It isn’t added to Google or anywhere else."}
        </DialogDescription>
      </DialogHeader>
      <DialogBody>
        <div className="flex flex-col gap-2">
          <Label htmlFor="event-title">Title</Label>
          <Input id="event-title" autoFocus={!event} maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <Label className="font-normal">
          <Switch checked={allDay} onCheckedChange={setAllDay} /> All day
        </Label>
        {when("Starts", start, changeStart)}
        {when("Ends", end, setEnd, start)}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Label htmlFor="event-repeat">Repeats</Label>
            <Select value={repeat} onValueChange={(v) => setRepeat(v as Repeat)}>
              <SelectTrigger id="event-repeat" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(REPEATS).map(([value, text]) => (
                  <SelectItem key={value} value={value}>
                    {text}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {repeat !== "never" && (
            <div className="flex flex-col gap-2">
              <Label htmlFor="event-until">Until (optional)</Label>
              <DatePicker id="event-until" value={until} min={start.slice(0, 10)} clearable placeholder="Forever" onChange={setUntil} />
            </div>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <Label htmlFor="event-place">Where (optional)</Label>
          <Input id="event-place" maxLength={300} value={place} onChange={(e) => setPlace(e.target.value)} />
        </div>
        {calendars.length > 0 && (
          <div className="flex flex-col gap-2">
            <span id="event-whose" className="text-sm font-medium">
              Whose
            </span>
            <div role="group" aria-labelledby="event-whose" className="flex flex-wrap gap-1.5">
              {calendars.map((c) => {
                const on = whose.includes(c.id)
                return (
                  <button
                    key={c.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() => setWhose(on ? whose.filter((id) => id !== c.id) : [...whose, c.id])}
                    className={cn(
                      "flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                      on ? "border-foreground/40 bg-accent font-medium" : "text-muted-foreground hover:bg-muted",
                    )}
                  >
                    <span className={cn("size-2 rounded-full", COLORS[c.color].dot)} /> {c.name}
                  </button>
                )
              })}
            </div>
            {!whose.length && <p className="text-xs text-muted-foreground">With nobody chosen, it’s for the whole household.</p>}
          </div>
        )}
        {problem && (
          <p role="alert" className="text-sm text-destructive">
            {problem}
          </p>
        )}
      </DialogBody>
      <DialogFooter>
        {event && (
          <Button type="button" variant="destructive" className="sm:mr-auto" disabled={remove.isPending} onClick={() => (sure ? remove.mutate(event.id) : setSure(true))}>
            <Trash2 /> {sure ? "Really delete it" : "Delete"}
          </Button>
        )}
        <Button type="submit" disabled={!!problem || !title.trim() || save.isPending}>
          {event ? "Save" : "Add"}
        </Button>
      </DialogFooter>
    </form>
  )
}

import { CalendarDays, ChevronLeft, ChevronRight, EyeOff, MapPin, Pencil, Plus } from "lucide-react"
import { useEffect, useState } from "react"

import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useCalendar, useSession } from "@/hooks/use-data"
import { useKept } from "@/hooks/use-kept"
import type { Calendar, LinkedCalendar } from "@/lib/api"
import { addDays, byDay, COLORS, dayKey, firstWeekday, monthDays, type Occurrence, startOfDay, timeOn } from "@/lib/calendar"
import { adminUrl } from "@/lib/urls"
import { cn } from "@/lib/utils"

const isBoolean = (v: unknown): v is boolean => typeof v === "boolean"
const isView = (v: unknown): v is "week" | "month" => v === "week" || v === "month"
const isList = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string")

/** Nothing until a calendar is linked or an event added, on the admin page. Each browser can put it away, or leave out
 *  someone's. */
export function CalendarCard() {
  const [hidden, setHidden] = useKept("calendar-hidden", false, isBoolean)
  const [view, setView] = useKept("calendar-view", "week", isView)
  const now = useNow()
  // null keeps up with today
  const [from, setFrom] = useState<Date | null>(null)
  const first = from ?? startOfDay(now)
  const month = new Date(first.getFullYear(), first.getMonth(), 1)
  const cells = view === "week" ? Array.from({ length: 7 }, (_, i) => addDays(first, i)) : monthDays(month, firstWeekday())
  const { data, isPlaceholderData } = useCalendar(dayKey(cells[0]), dayKey(addDays(cells.at(-1)!, 1)))
  if (!data) return null
  if (hidden)
    return (
      <Button variant="ghost" size="sm" className="self-start text-muted-foreground" onClick={() => setHidden(false)}>
        <CalendarDays /> Show the calendar
      </Button>
    )
  return (
    <Agenda
      data={data}
      loading={isPlaceholderData}
      now={now}
      view={view}
      onView={setView}
      first={first}
      isToday={!from}
      cells={cells}
      onGo={(day) => setFrom(day && dayKey(day) !== dayKey(now) ? day : null)}
      onHide={() => setHidden(true)}
    />
  )
}

/** Moves along every minute, so past events fade and midnight brings the next day. */
function useNow(): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000)
    return () => clearInterval(timer)
  }, [])
  return now
}

const MONTHS = Array.from({ length: 12 }, (_, i) => i)
const short = (d: Date) => d.toLocaleDateString(undefined, { month: "short", day: "numeric" })

function Agenda({ data, loading, now, view, onView, first, isToday, cells, onGo, onHide }: {
  data: Calendar
  loading: boolean
  now: Date
  view: "week" | "month"
  onView: (v: "week" | "month") => void
  /** The first of the 7 days, or a day in the month */
  first: Date
  isToday: boolean
  cells: Date[]
  onGo: (day: Date | null) => void
  onHide: () => void
}) {
  const { data: session } = useSession()
  const [without, setWithout] = useKept("calendar-without", [], isList)
  const calendars = new Map(data.calendars.map((c) => [c.id, c]))
  const days = byDay(
    data.events
      .map((e) => ({ ...e, calendars: e.calendars.filter((id) => calendars.has(id) && !without.includes(id)) }))
      .filter((e) => e.calendars.length),
  )
  const admin = adminUrl(session)
  const [firstYear, lastYear] = data.years
  const step = (n: number) => (view === "week" ? addDays(first, n * 7) : new Date(first.getFullYear(), first.getMonth() + n, 1))
  const canGo = (day: Date) => day.getFullYear() >= firstYear && day.getFullYear() <= lastYear
  const goTo = (year: number, month: number) =>
    // back in this month, so back to today
    onGo(year === now.getFullYear() && month === now.getMonth() ? null : new Date(year, month, 1))
  const unit = view === "week" ? "7 days" : "month"

  return (
    <section aria-label="Calendar" className="flex flex-col gap-4 rounded-xl border bg-card p-4 shadow-sm sm:p-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 className="font-semibold">Calendar</h2>
        {data.calendars.length > 1 && (
          <div role="group" aria-label="Whose calendars to show" className="flex flex-wrap gap-1.5">
            {data.calendars.map((c) => {
              const on = !without.includes(c.id)
              return (
                <button
                  key={c.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => setWithout(on ? [...without, c.id] : without.filter((id) => id !== c.id))}
                  className={cn(
                    "flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
                    !on && "text-muted-foreground line-through",
                  )}
                >
                  <span className={cn("size-2 rounded-full", on ? COLORS[c.color].dot : "border border-muted-foreground")} /> {c.name}
                </button>
              )
            })}
          </div>
        )}
        <div className="ml-auto flex items-center gap-1">
          {admin && (
            <Button variant="outline" size="sm" asChild>
              <a href={`${admin}/?add-event=${dayKey(first)}`}>
                <Plus /> Add event
              </a>
            </Button>
          )}
          <Button variant="ghost" size="icon-sm" title="Hide the calendar in this browser" aria-label="Hide the calendar in this browser" onClick={onHide}>
            <EyeOff />
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon-sm" aria-label={`Previous ${unit}`} disabled={!canGo(step(-1))} onClick={() => onGo(step(-1))}>
            <ChevronLeft />
          </Button>
          <Button variant="outline" size="icon-sm" aria-label={`Next ${unit}`} disabled={!canGo(step(1))} onClick={() => onGo(step(1))}>
            <ChevronRight />
          </Button>
        </div>
        <Pick label="Month" value={first.getMonth()} options={MONTHS.map((m) => [m, new Date(2026, m, 1).toLocaleDateString(undefined, { month: "long" })])} onChange={(m) => goTo(first.getFullYear(), m)} />
        <Pick label="Year" value={first.getFullYear()} options={Array.from({ length: lastYear - firstYear + 1 }, (_, i) => [firstYear + i, String(firstYear + i)])} onChange={(y) => goTo(y, first.getMonth())} />
        {!isToday && (
          <Button variant="ghost" size="sm" onClick={() => onGo(null)}>
            Today
          </Button>
        )}
        {view === "week" && (
          <span className="text-sm text-muted-foreground" aria-live="polite">
            {short(cells[0])} – {short(cells[6])}
          </span>
        )}
        <div role="group" aria-label="How much to show" className="ml-auto flex rounded-lg bg-muted p-0.5">
          {(["week", "month"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => onView(v)}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                view === v ? "bg-background shadow-xs" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {v === "week" ? "7 days" : "Month"}
            </button>
          ))}
        </div>
      </div>

      <div aria-busy={loading} className={cn("transition-opacity", loading && "opacity-50")}>
        {view === "week" ? (
          <Week days={days} calendars={calendars} now={now} cells={cells} admin={admin} />
        ) : (
          <Month key={dayKey(first)} days={days} calendars={calendars} now={now} cells={cells} admin={admin} first={first} />
        )}
      </div>
    </section>
  )
}

function Pick({ label, value, options, onChange }: { label: string; value: number; options: [number, string][]; onChange: (v: number) => void }) {
  return (
    <Select value={String(value)} onValueChange={(v) => onChange(Number(v))}>
      <SelectTrigger size="sm" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {options.map(([v, text]) => (
          <SelectItem key={v} value={String(v)}>
            {text}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

type Shown = {
  days: Map<string, Occurrence[]>
  calendars: Map<string, LinkedCalendar>
  now: Date
  cells: Date[]
  /** The admin page, for someone at home */
  admin?: string
}

/** Side by side when there's room. On a phone, only the days with something on. */
function Week({ days, cells, ...rest }: Shown) {
  const today = dayKey(rest.now)
  const empty = cells.every((d) => !days.has(dayKey(d)))
  return (
    <>
      {empty && <p className="text-sm text-muted-foreground lg:hidden">Nothing in these 7 days.</p>}
      <ol className="grid gap-4 lg:grid-cols-7 lg:gap-3">
        {cells.map((day) => {
          const events = days.get(dayKey(day)) ?? []
          return (
            <li key={dayKey(day)} className={cn("min-w-0 flex-col gap-2 lg:flex", events.length ? "flex" : "hidden")}>
              <h3 className="flex items-baseline gap-1.5 border-b pb-1.5 text-sm">
                <span className={cn("font-medium", dayKey(day) === today && "text-primary")}>{dayKey(day) === today ? "Today" : day.toLocaleDateString(undefined, { weekday: "short" })}</span>
                <span className="text-xs text-muted-foreground">{day.toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span>
              </h3>
              {events.length ? <EventList events={events} day={day} {...rest} /> : <p className="text-xs text-muted-foreground">Nothing</p>}
            </li>
          )
        })}
      </ol>
    </>
  )
}

function Month({ days, cells, first, ...rest }: Shown & { first: Date }) {
  const { calendars, now } = rest
  const [picked, setPicked] = useState<Date | null>(null)
  const today = dayKey(now)
  const chosen = picked ?? first
  const events = days.get(dayKey(chosen)) ?? []

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_18rem]">
      <div className="min-w-0">
        <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg border bg-border">
          {cells.slice(0, 7).map((d) => (
            <div key={d.getDay()} aria-hidden className="bg-card py-1.5 text-center text-xs text-muted-foreground">
              {d.toLocaleDateString(undefined, { weekday: "short" })}
            </div>
          ))}
          {cells.map((day) => {
            const key = dayKey(day)
            const on = days.get(key) ?? []
            const isChosen = key === dayKey(chosen)
            return (
              <button
                key={key}
                type="button"
                aria-pressed={isChosen}
                aria-current={key === today ? "date" : undefined}
                aria-label={`${day.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}, ${on.length === 1 ? "1 event" : `${on.length || "no"} events`}`}
                onClick={() => setPicked(day)}
                className={cn(
                  "flex min-h-12 min-w-0 flex-col items-stretch gap-0.5 bg-card p-1 text-left outline-none hover:bg-muted focus-visible:z-10 focus-visible:ring-3 focus-visible:ring-ring/50 sm:min-h-24",
                  day.getMonth() !== first.getMonth() && "text-muted-foreground opacity-60",
                  isChosen && "bg-accent hover:bg-accent",
                )}
              >
                <span className={cn("flex size-6 items-center justify-center self-center rounded-full text-xs tabular-nums sm:self-start", key === today && "bg-primary font-semibold text-primary-foreground")}>
                  {day.getDate()}
                </span>
                <span className="flex justify-center gap-0.5 sm:hidden">
                  {on.slice(0, 3).map((e, i) => (
                    <span key={i} className={cn("size-1.5 rounded-full", COLORS[calendars.get(e.calendars[0])!.color].dot)} />
                  ))}
                </span>
                {on.slice(0, on.length > 3 ? 2 : 3).map((e, i) => (
                  <span key={i} className={cn("hidden truncate rounded-sm border-l-2 px-1 text-xs sm:block", COLORS[calendars.get(e.calendars[0])!.color].chip)}>
                    {e.title}
                  </span>
                ))}
                {on.length > 3 && <span className="hidden px-1 text-xs text-muted-foreground sm:block">{on.length - 2} more</span>}
              </button>
            )
          })}
        </div>
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <h3 className="flex items-center gap-2 border-b pb-1.5 text-sm font-medium">
          <span className="flex-1">{chosen.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}</span>
          {rest.admin && (
            <Button variant="ghost" size="icon-xs" asChild>
              <a href={`${rest.admin}/?add-event=${dayKey(chosen)}`} aria-label="Add an event on this day" title="Add an event on this day">
                <Plus />
              </a>
            </Button>
          )}
        </h3>
        {events.length ? <EventList events={events} day={chosen} {...rest} /> : <p className="text-sm text-muted-foreground">Nothing on this day.</p>}
      </div>
    </div>
  )
}

function EventList({ events, day, calendars, now, admin }: { events: Occurrence[]; day: Date } & Omit<Shown, "days" | "cells">) {
  return (
    <ul className="flex flex-col gap-1.5">
      {events.map((e, i) => {
        const whose = e.calendars.map((id) => calendars.get(id)!)
        return (
          <li key={i} className={cn("min-w-0 rounded-md border-l-3 px-2 py-1.5 text-sm", COLORS[whose[0].color].chip, e.to <= now && "opacity-55")}>
            <span className="flex items-start gap-1">
              <span className="min-w-0 flex-1 leading-snug font-medium break-words">{e.title}</span>
              {admin && e.id && (
                <a
                  href={`${admin}/?event=${e.id}`}
                  aria-label={`Edit ${e.title}`}
                  title="Edit"
                  className="rounded-sm p-0.5 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
                >
                  <Pencil className="size-3" />
                </a>
              )}
            </span>
            <span className="block text-xs text-muted-foreground">{timeOn(e, day)}</span>
            {e.location && (
              <span className="flex items-center gap-1 text-xs text-muted-foreground" title={e.location}>
                <MapPin className="size-3 shrink-0" /> <span className="truncate">{e.location}</span>
              </span>
            )}
            {calendars.size > 1 && (
              <span className="mt-0.5 flex flex-wrap gap-x-2 text-xs text-muted-foreground">
                {whose.map((c) => (
                  <span key={c.id} className="flex items-center gap-1">
                    <span className={cn("size-1.5 rounded-full", COLORS[c.color].dot)} /> {c.name}
                  </span>
                ))}
              </span>
            )}
          </li>
        )
      })}
    </ul>
  )
}

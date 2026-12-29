import type { CalendarColor, CalendarEvent } from "@/lib/api"

/** Written out in full, so Tailwind finds them */
export const COLORS: Record<CalendarColor, { dot: string; chip: string }> = {
  blue: { dot: "bg-blue-500", chip: "border-blue-500 bg-blue-500/12" },
  green: { dot: "bg-emerald-500", chip: "border-emerald-500 bg-emerald-500/12" },
  purple: { dot: "bg-violet-500", chip: "border-violet-500 bg-violet-500/12" },
  orange: { dot: "bg-orange-500", chip: "border-orange-500 bg-orange-500/12" },
  pink: { dot: "bg-pink-500", chip: "border-pink-500 bg-pink-500/12" },
  teal: { dot: "bg-cyan-600", chip: "border-cyan-600 bg-cyan-600/12" },
  red: { dot: "bg-red-500", chip: "border-red-500 bg-red-500/12" },
  yellow: { dot: "bg-yellow-500", chip: "border-yellow-500 bg-yellow-500/12" },
}
export const COLOR_NAMES = Object.keys(COLORS) as CalendarColor[]

export const addDays = (day: Date, n: number) => new Date(day.getFullYear(), day.getMonth(), day.getDate() + n)
export const startOfDay = (d: Date) => addDays(d, 0)
/** "2026-12-28", in this browser's time zone */
export const dayKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`

/** A day comes without a time, and means that day wherever you are. */
function moment(text: string): Date {
  if (text.length > 10) return new Date(text)
  const [y, m, d] = text.split("-").map(Number)
  return new Date(y, m - 1, d)
}

export type Occurrence = CalendarEvent & { from: Date; to: Date }

/** Events by the day they're on. Longer ones are on each of their days; those for a whole day come first. */
export function byDay(events: CalendarEvent[]): Map<string, Occurrence[]> {
  const days = new Map<string, Occurrence[]>()
  for (const e of events) {
    const [from, to] = [moment(e.start), moment(e.end)]
    // the end isn't part of it: a party until midnight isn't on the next day too
    const last = startOfDay(new Date(Math.max(from.getTime(), to.getTime() - 1)))
    for (let day = startOfDay(from), n = 0; day <= last && n < 400; day = addDays(day, 1), n++) {
      const key = dayKey(day)
      if (!days.has(key)) days.set(key, [])
      days.get(key)!.push({ ...e, from, to })
    }
  }
  for (const list of days.values()) list.sort((a, b) => Number(b.all_day) - Number(a.all_day) || a.from.getTime() - b.from.getTime())
  return days
}

const time = (d: Date) => d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })

/** When it is on this day: "All day", "9:00 AM – 10:00 AM", or only its end on a later day. */
export function timeOn(e: Occurrence, day: Date): string {
  const next = addDays(day, 1)
  if (e.all_day || (e.from < day && e.to >= next)) return "All day"
  if (e.from < day) return `Until ${time(e.to)}`
  if (e.to > next) return `From ${time(e.from)}`
  return e.to > e.from ? `${time(e.from)} – ${time(e.to)}` : time(e.from)
}

/** 0 for Sunday, 1 for Monday: whatever is usual where this browser is from */
export function firstWeekday(): number {
  const locale = new Intl.Locale(navigator.language) as Intl.Locale & { getWeekInfo?: () => { firstDay: number }; weekInfo?: { firstDay: number } }
  return ((locale.getWeekInfo?.() ?? locale.weekInfo)?.firstDay ?? 7) % 7
}

/** The weeks a month touches, in full */
export function monthDays(month: Date, weekStart: number): Date[] {
  const first = new Date(month.getFullYear(), month.getMonth(), 1)
  const lead = (first.getDay() - weekStart + 7) % 7
  const length = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate()
  return Array.from({ length: Math.ceil((lead + length) / 7) * 7 }, (_, i) => addDays(first, i - lead))
}

/** "18:30" the way this browser writes it: "6:30 PM" or "18:30" */
export function clock(value: string): string {
  const [h, m] = value.split(":").map(Number)
  return time(new Date(2000, 0, 1, h, m))
}

/** A typed time as "18:30": understands "6:30 pm", "630p", "18:30", "6" and "noon". Null if it isn't one. */
export function readClock(text: string, twelveHour = new Intl.DateTimeFormat(undefined, { hour: "numeric" }).resolvedOptions().hour12): string | null {
  const t = text.toLowerCase().replace(/[\s.\u202f]/g, "")
  if (t === "noon") return "12:00"
  if (t === "midnight") return "00:00"
  const found = /^(\d{1,2}?):?(\d\d)?(am?|pm?)?$/.exec(t)
  if (!found) return null
  const [, digits, minutes = "00", half] = found
  let hour = Number(digits)
  if (half) {
    if (hour < 1 || hour > 12) return null
    hour = (hour % 12) + (half[0] === "p" ? 12 : 0)
  } else if (twelveHour && !digits.startsWith("0") && hour >= 1 && hour <= 6) {
    hour += 12 // "6" is more likely dinner than dawn
  }
  return hour > 23 || Number(minutes) > 59 ? null : `${String(hour).padStart(2, "0")}:${minutes}`
}

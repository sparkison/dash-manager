import { CalendarDays, X } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Calendar } from "@/components/ui/calendar"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { dayKey, firstWeekday } from "@/lib/calendar"
import { cn } from "@/lib/utils"

const toDate = (day: string) => new Date(`${day}T00:00`)

/** A day as "2026-12-28", or "" for none. With `clearable` it can be emptied again. */
export function DatePicker({ id, value, onChange, min, clearable, placeholder = "Pick a day", className }: {
  id: string
  value: string
  onChange: (day: string) => void
  min?: string
  clearable?: boolean
  placeholder?: string
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const [today] = useState(() => dayKey(new Date()))
  const day = value ? toDate(value) : undefined
  const pick = (next: string) => {
    onChange(next)
    setOpen(false)
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button id={id} type="button" variant="outline" className={cn("min-w-0 justify-start font-normal", !day && "text-muted-foreground", className)}>
          <CalendarDays className="text-muted-foreground" />
          <span className="truncate">{day ? day.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric", year: "numeric" }) : placeholder}</span>
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        collisionPadding={8}
        className="w-auto gap-1 p-1"
        onOpenAutoFocus={(e) => {
          // on the day, not the arrows. The calendar's own autoFocus is too early inside a dialog, which takes it back
          e.preventDefault()
          ;(e.currentTarget as HTMLElement).querySelector<HTMLElement>("td button[tabindex='0']")?.focus()
        }}
      >
        <Calendar
          mode="single"
          required
          weekStartsOn={firstWeekday() as 0 | 1 | 2 | 3 | 4 | 5 | 6}
          defaultMonth={day ?? (min ? toDate(min) : undefined)}
          disabled={min ? { before: toDate(min) } : undefined}
          selected={day}
          onSelect={(d: Date) => pick(dayKey(d))}
        />
        <div className="flex justify-between px-1 pb-1">
          <Button type="button" variant="ghost" size="sm" disabled={!!min && today < min} onClick={() => pick(today)}>
            Today
          </Button>
          {clearable && day && (
            <Button type="button" variant="ghost" size="sm" onClick={() => pick("")}>
              <X /> Clear
            </Button>
          )}
        </div>
      </PopoverContent>
    </Popover>
  )
}

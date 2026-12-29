import { useRef, useState } from "react"

import { Input } from "@/components/ui/input"
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover"
import { clock, readClock } from "@/lib/calendar"
import { cn } from "@/lib/utils"

const STEP = 15
const DAY = 24 * 60
/** Every quarter of an hour from `first`, in minutes, until midnight */
const timesFrom = (first: number) =>
  Array.from({ length: Math.ceil((DAY - first) / STEP) }, (_, i) => first + i * STEP).map((m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`)
const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3))
const length = (min: number) => [min >= 60 && `${Math.floor(min / 60)} hr`, min % 60 && `${min % 60} min`].filter(Boolean).join(" ")
/** On a touch screen the list is enough, and a keyboard would cover it. */
const touch = window.matchMedia("(pointer: coarse)").matches

/** Scrolls the list, and nothing around it, to this one. */
function center(item: HTMLElement | null) {
  const list = item?.parentElement
  if (list) list.scrollTop = item.offsetTop - (list.clientHeight - item.offsetHeight) / 2
}

/** A time as "18:30": pick it from the list, or type it. With `after`, only later ones are listed, with how long that is. */
export function TimePicker({ id, label, value, onChange, after, className }: {
  id: string
  label: string
  value: string
  onChange: (time: string) => void
  after?: string
  className?: string
}) {
  const [open, setOpen] = useState(false)
  const [text, setText] = useState<string | null>(null) // while typing
  const [moved, setMoved] = useState<number | null>(null) // by the arrow keys
  const input = useRef<HTMLInputElement>(null)

  const times = timesFrom(after ? minutes(after) + STEP : 0)
  const wanted = (text !== null && readClock(text)) || value
  const nearest = Math.max(0, times.findLastIndex((t) => t <= wanted))
  const at = Math.min(moved ?? nearest, times.length - 1)

  const close = () => {
    setOpen(false)
    setText(null)
    setMoved(null)
  }
  const pick = (t: string | null) => {
    if (t && t !== value) onChange(t)
    close()
  }
  const enter = () => pick(moved !== null ? times[at] : text !== null ? readClock(text) : null)
  const show = () => setOpen(times.length > 0)

  return (
    <Popover open={open} onOpenChange={(next) => !next && close()}>
      <PopoverAnchor asChild>
        <Input
          ref={input}
          id={id}
          role="combobox"
          aria-label={label}
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-autocomplete="none"
          aria-activedescendant={open ? `${id}-${times[at]}` : undefined}
          autoComplete="off"
          inputMode={touch ? "none" : undefined}
          className={className}
          value={text ?? clock(value)}
          onFocus={(e) => e.target.select()}
          onClick={show}
          onChange={(e) => {
            setText(e.target.value)
            setMoved(null)
            show()
          }}
          onBlur={() => pick(text !== null ? readClock(text) : null)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" || e.key === "ArrowUp") {
              e.preventDefault()
              if (!open) return show()
              setMoved(Math.max(0, Math.min(times.length - 1, at + (e.key === "ArrowDown" ? 1 : -1))))
            } else if (e.key === "Enter" && (open || text !== null)) {
              e.preventDefault() // it's for the list, not the form
              enter()
            }
          }}
        />
      </PopoverAnchor>
      <PopoverContent
        align="start"
        collisionPadding={8}
        className="w-48 p-1"
        onOpenAutoFocus={(e) => e.preventDefault()}
        onCloseAutoFocus={(e) => e.preventDefault()}
        onInteractOutside={(e) => input.current?.contains(e.target as Node) && e.preventDefault()}
      >
        {/* A dialog stops everything outside it from scrolling, and this is outside it */}
        <div id={`${id}-list`} role="listbox" aria-label={label} className="relative max-h-56 overflow-y-auto overscroll-contain" onWheel={(e) => e.stopPropagation()} onTouchMove={(e) => e.stopPropagation()}>
          {times.map((t, i) => (
            <div
              key={t}
              ref={i === at ? center : undefined}
              id={`${id}-${t}`}
              role="option"
              aria-selected={t === value}
              onMouseDown={(e) => e.preventDefault()} // the field stays focused
              onClick={() => pick(t)}
              className={cn(
                "flex cursor-default items-baseline justify-between gap-3 rounded-md px-2 py-1 tabular-nums select-none pointer-coarse:py-2",
                i === at ? "bg-accent text-accent-foreground" : "hover:bg-muted",
                t === value && "font-medium",
              )}
            >
              {clock(t)}
              {after && <span className="text-xs font-normal text-muted-foreground">{length(minutes(t) - minutes(after))}</span>}
            </div>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  )
}

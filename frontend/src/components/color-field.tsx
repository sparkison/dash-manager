import { Check, Image } from "lucide-react"
import { useState } from "react"

import { Input } from "@/components/ui/input"
import { useChange } from "@/hooks/use-data"
import { api } from "@/lib/api"
import { cn } from "@/lib/utils"

const COLORS: [color: string, name: string][] = [
  ["#e5484d", "Red"],
  ["#e58325", "Orange"],
  ["#cd9d49", "Gold"],
  ["#46a758", "Green"],
  ["#12a594", "Teal"],
  ["#3e8ef7", "Blue"],
  ["#8e6cef", "Purple"],
  ["#e054a6", "Pink"],
]
const HEX = /^#?([0-9a-f]{6})$/i

type Props = { id: string | null; value: string | null; suggested?: string; onPick?: (color: string | null) => void }

/** What a card glows in, changed right away. For one that isn't there yet, `id` is null and `onPick` keeps it. */
export function ColorField({ id, value, suggested, onPick }: Props) {
  const change = useChange(api.setColor)
  const [typed, setTyped] = useState<string | null>(null)
  const set = (color: string | null) => {
    setTyped(null)
    if (color === value) return
    if (id) change.mutate({ id, color })
    else onPick?.(color)
  }
  const colors = suggested && !COLORS.some(([c]) => c === suggested) ? [[suggested, "Its own color"] as [string, string], ...COLORS] : COLORS
  const hex = typed?.trim().match(HEX)?.[1]
  const finish = () => (hex ? set(`#${hex.toLowerCase()}`) : setTyped(null))
  return (
    <div role="group" aria-label="Card color" className="flex flex-col gap-2">
      <span className="text-sm leading-none font-medium">Card color</span>
      <div className="flex flex-wrap items-center gap-2">
        <Swatch label="From its logo" on={!value} disabled={change.isPending} onClick={() => set(null)}>
          <Image className="size-4 text-muted-foreground" aria-hidden />
        </Swatch>
        {colors.map(([c, name]) => (
          <Swatch key={c} label={name} color={c} on={c === value} disabled={change.isPending} onClick={() => set(c)}>
            {c === value && <Check className="size-4 text-white drop-shadow-[0_0_1px_#000]" aria-hidden />}
          </Swatch>
        ))}
        <Input
          aria-label="Color code"
          placeholder="#rrggbb"
          autoComplete="off"
          spellCheck={false}
          maxLength={7}
          value={typed ?? value ?? ""}
          aria-invalid={typed !== null && typed.length >= 7 && !hex}
          onChange={(e) => setTyped(e.target.value)}
          onBlur={finish}
          onKeyDown={(e) => {
            if (e.key !== "Enter") return
            e.preventDefault() // it would save the whole form
            finish()
          }}
          className="w-24 font-mono"
          style={value && typed === null ? { borderColor: value } : undefined}
        />
      </div>
    </div>
  )
}

function Swatch({ label, color, on, children, ...props }: { label: string; color?: string; on: boolean } & React.ComponentProps<"button">) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      aria-pressed={on}
      className={cn(
        "flex size-7 items-center justify-center rounded-full border outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
        on && "ring-2 ring-foreground ring-offset-2 ring-offset-popover",
      )}
      style={{ backgroundColor: color }}
      {...props}
    >
      {children}
    </button>
  )
}

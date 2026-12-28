import { ChevronLeft, ChevronRight, Pause, Play } from "lucide-react"

import { Button } from "@/components/ui/button"
import type { Cycle } from "@/hooks/use-weather-preview"

/** In development, with ?weather=cycle */
export function WeatherCycleBar({ cycle }: { cycle: Cycle }) {
  return (
    <div className="fixed inset-x-0 bottom-4 z-50 mx-auto flex w-fit items-center gap-1 rounded-full border bg-popover p-1.5 text-sm text-popover-foreground shadow-lg">
      <Button variant="ghost" size="icon-sm" aria-label="Previous weather" onClick={() => cycle.step(-1)}>
        <ChevronLeft />
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label={cycle.paused ? "Play" : "Pause"} onClick={cycle.toggle}>
        {cycle.paused ? <Play /> : <Pause />}
      </Button>
      <span className="w-52 text-center">
        {cycle.label} <span className="text-muted-foreground">{cycle.position}</span>
      </span>
      <Button variant="ghost" size="icon-sm" aria-label="Next weather" onClick={() => cycle.step(1)}>
        <ChevronRight />
      </Button>
    </div>
  )
}

import { useEffect, useState } from "react"

const CODES: Record<string, number> = { clear: 0, partly: 2, overcast: 3, fog: 45, drizzle: 53, rain: 63, snow: 73, storm: 95 }
const CYCLE = [
  ["Clear", "clear"],
  ["Clear, night", "clear-night"],
  ["Partly cloudy", "partly"],
  ["Partly cloudy, night", "partly-night"],
  ["Overcast", "overcast"],
  ["Overcast, night", "overcast-night"],
  ["Fog", "fog"],
  ["Fog, night", "fog-night"],
  ["Drizzle", "drizzle"],
  ["Drizzle, night", "drizzle-night"],
  ["Light rain", "61"],
  ["Rain", "rain"],
  ["Heavy rain", "65"],
  ["Rain, night", "rain-night"],
  ["Light snow", "71"],
  ["Snow", "snow"],
  ["Heavy snow", "75"],
  ["Snow, night", "snow-night"],
  ["Thunderstorms", "storm"],
  ["Thunderstorms, night", "storm-night"],
] as const
const SECONDS = 5

function parse(asked: string) {
  const [name, night] = asked.split("-")
  const code = CODES[name] ?? Number(name)
  return Number.isFinite(code) ? { code, is_day: night !== "night" } : null
}

/**
 * Other weather than there is, to see what it looks like. In development only: ?weather=snow, clear-night or 75 (any
 * WMO code), or ?weather=cycle to go through them all.
 */
export function useWeatherPreview() {
  const [asked] = useState(() => (import.meta.env.DEV ? new URLSearchParams(location.search).get("weather") : null))
  const [at, setAt] = useState(0)
  const [paused, setPaused] = useState(false)
  const cycling = asked === "cycle"

  // counts from the last change, so going back or forth by hand gives it the full time too
  useEffect(() => {
    if (!cycling || paused) return
    const timer = setTimeout(() => setAt((at + 1) % CYCLE.length), SECONDS * 1000)
    return () => clearTimeout(timer)
  }, [cycling, paused, at])

  if (!asked) return { weather: null, cycle: null }
  if (!cycling) return { weather: parse(asked), cycle: null }
  const [label, value] = CYCLE[at]
  return {
    weather: parse(value),
    cycle: {
      label,
      position: `${at + 1} of ${CYCLE.length}`,
      paused,
      toggle: () => setPaused(!paused),
      step: (by: 1 | -1) => setAt((at + by + CYCLE.length) % CYCLE.length),
    },
  }
}
export type Cycle = NonNullable<ReturnType<typeof useWeatherPreview>["cycle"]>

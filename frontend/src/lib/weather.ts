import clearDay from "@meteocons/svg/fill/clear-day.svg?raw"
import clearNight from "@meteocons/svg/fill/clear-night.svg?raw"
import drizzle from "@meteocons/svg/fill/drizzle.svg?raw"
import fog from "@meteocons/svg/fill/fog.svg?raw"
import overcast from "@meteocons/svg/fill/overcast.svg?raw"
import partlyCloudyDay from "@meteocons/svg/fill/partly-cloudy-day.svg?raw"
import partlyCloudyNight from "@meteocons/svg/fill/partly-cloudy-night.svg?raw"
import rain from "@meteocons/svg/fill/rain.svg?raw"
import snow from "@meteocons/svg/fill/snow.svg?raw"
import thunderstorms from "@meteocons/svg/fill/thunderstorms-rain.svg?raw"
import { Cloud, CloudDrizzle, CloudFog, CloudLightning, CloudMoon, CloudRain, CloudSnow, CloudSun, type LucideIcon, Moon, Sun } from "lucide-react"

export type Sky = "clear" | "partly" | "overcast" | "fog" | "drizzle" | "rain" | "snow" | "storm"
type Look = {
  sky: Sky
  text: string
  /** How hard it's coming down */
  strength: 1 | 2 | 3
  /** Moves */
  image: string
  /** Doesn't, for anyone who asked their device for less motion */
  Still: LucideIcon
}

const SPIN = 60 // seconds for the sun to turn once
const SLOWER = 2.5 // times, for everything else that moves

/** The icons as made are restless for something that's always on screen: their sun turns in 6 seconds. */
function calm(svg: string): string {
  const slowed = svg.replace(/\b(dur|begin)="([\d.]+)s"/g, (_, name: string, seconds: string) =>
    name === "dur" && seconds === "6" ? `dur="${SPIN}s"` : `${name}="${Number(seconds) * SLOWER}s"`,
  )
  return `data:image/svg+xml,${encodeURIComponent(slowed)}`
}
const IMAGES = new Map<string, string>()
const image = (svg: string) => IMAGES.get(svg) ?? IMAGES.set(svg, calm(svg)).get(svg)!

const LIGHT = new Set([51, 56, 61, 66, 71, 77, 80, 85])
const HEAVY = new Set([55, 57, 65, 67, 75, 82, 86, 99])

/** WMO weather codes, which Open-Meteo reports */
export function describe(code: number, day = true): Look {
  const look = (sky: Sky, text: string, svg: string, Still: LucideIcon): Look => ({
    sky, text, image: image(svg), Still, strength: LIGHT.has(code) ? 1 : HEAVY.has(code) ? 3 : 2,
  })
  if (code === 0) return look("clear", "Clear", day ? clearDay : clearNight, day ? Sun : Moon)
  if (code <= 2) return look("partly", "Partly cloudy", day ? partlyCloudyDay : partlyCloudyNight, day ? CloudSun : CloudMoon)
  if (code === 3) return look("overcast", "Overcast", overcast, Cloud)
  if (code <= 48) return look("fog", "Fog", fog, CloudFog)
  if (code <= 57) return look("drizzle", "Drizzle", drizzle, CloudDrizzle)
  if (code <= 67 || (code >= 80 && code <= 82)) return look("rain", "Rain", rain, CloudRain)
  if (code <= 86) return look("snow", "Snow", snow, CloudSnow)
  return look("storm", "Thunderstorms", thunderstorms, CloudLightning)
}

/**
 * In development, ?weather=snow shows that instead, and ?weather=clear-night the same after dark. Any WMO code works
 * too, such as 75 for heavy snow.
 */
export function pretend(): { code: number; is_day: boolean } | null {
  const asked = import.meta.env.DEV && new URLSearchParams(location.search).get("weather")
  if (!asked) return null
  const [name, night] = asked.split("-")
  const codes: Record<string, number> = { clear: 0, partly: 2, overcast: 3, fog: 45, drizzle: 53, rain: 63, snow: 73, storm: 95 }
  const code = codes[name] ?? Number(name)
  return Number.isFinite(code) ? { code, is_day: night !== "night" } : null
}

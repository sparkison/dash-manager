import { Cloud, CloudDrizzle, CloudFog, CloudLightning, CloudMoon, CloudRain, CloudSnow, CloudSun, type LucideIcon, Moon, Sun } from "lucide-react"

import { useWeather } from "@/hooks/use-data"

/** WMO weather codes, which Open-Meteo reports */
function describe(code: number, day = true): [LucideIcon, string] {
  if (code === 0) return [day ? Sun : Moon, "Clear"]
  if (code <= 2) return [day ? CloudSun : CloudMoon, "Partly cloudy"]
  if (code === 3) return [Cloud, "Overcast"]
  if (code <= 48) return [CloudFog, "Fog"]
  if (code <= 57) return [CloudDrizzle, "Drizzle"]
  if (code <= 67 || (code >= 80 && code <= 82)) return [CloudRain, "Rain"]
  if (code <= 86) return [CloudSnow, "Snow"]
  return [CloudLightning, "Thunderstorms"]
}
const degrees = (t: number) => `${Math.round(t)}°`

/** Nothing without a town, and nothing while the service can't be reached. */
export function WeatherCard() {
  const { data } = useWeather()
  if (!data) return null
  const [Icon, now] = describe(data.code, data.is_day)
  const wet = (amount: number) => (amount ? `${amount.toFixed(data.wet_unit === "in" ? 2 : 0)} ${data.wet_unit}` : "none")
  return (
    <section aria-label="Weather" className="flex flex-wrap items-center gap-x-8 gap-y-3 rounded-xl border bg-card px-5 py-4">
      <div className="flex items-center gap-3">
        <Icon className="size-9 text-chart-1" aria-hidden />
        <div>
          <div className="text-2xl leading-tight font-semibold">{degrees(data.temperature)}</div>
          <div className="text-sm text-muted-foreground">
            {now}
            {data.place && ` in ${data.place}`}
          </div>
        </div>
      </div>
      <ul className="flex w-full justify-between gap-x-6 sm:w-auto sm:flex-1 sm:justify-start">
        {data.days.map((d, i) => {
          const [DayIcon, text] = describe(d.code)
          return (
            <li key={d.date} className="flex flex-col items-center gap-1 text-sm">
              <span className="text-muted-foreground">{i ? new Date(`${d.date}T00:00`).toLocaleDateString("en-US", { weekday: "short" }) : "Today"}</span>
              <DayIcon className="size-5 text-muted-foreground" aria-label={text} />
              <span>
                {degrees(d.high)} <span className="text-muted-foreground">{degrees(d.low)}</span>
              </span>
            </li>
          )
        })}
      </ul>
      <div className="text-sm text-muted-foreground">
        <p>Rain or snow, last 7 days: {wet(data.wet_past)}</p>
        <p>
          Next {data.days.length} days: {wet(data.wet_ahead)}
        </p>
        <a href="https://open-meteo.com/" target="_blank" rel="noreferrer" className="text-xs underline-offset-4 hover:underline">
          Open-Meteo
        </a>
      </div>
    </section>
  )
}

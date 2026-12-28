import { WeatherScene } from "@/components/weather-scene"
import { useWeather } from "@/hooks/use-data"
import { describe, pretend } from "@/lib/weather"
import { cn } from "@/lib/utils"

const degrees = (t: number) => `${Math.round(t)}°`

/** Nothing without a town, and nothing while the service can't be reached. */
export function WeatherCard() {
  const { data } = useWeather()
  if (!data) return null
  const { code, is_day } = pretend() ?? data
  const now = describe(code, is_day)
  const wet = (amount: number) => (amount ? `${amount.toFixed(data.wet_unit === "in" ? 2 : 0)} ${data.wet_unit}` : "none")
  return (
    <section
      aria-label="Weather"
      className={cn(
        "relative isolate flex flex-wrap items-center gap-x-8 gap-y-3 overflow-hidden rounded-xl border bg-card px-5 py-4 text-card-foreground shadow-sm",
        is_day
          ? "[--muted-foreground:oklch(0.43_0.01_286)] dark:[--muted-foreground:oklch(0.76_0.01_286)]" // readable on the sky
          : "dark", // a night sky, whichever theme the page is in
      )}
    >
      <WeatherScene sky={now.sky} day={is_day} strength={now.strength} />
      <div className="flex items-center gap-3">
        <WeatherIcon look={now} className="-my-3 -ml-3 size-20" />
        <div>
          <div className="text-2xl leading-tight font-semibold">{degrees(data.temperature)}</div>
          <div className="text-sm text-muted-foreground">
            {now.text}
            {data.place && ` in ${data.place}`}
          </div>
        </div>
      </div>
      <ul className="flex w-full justify-between gap-x-6 sm:w-auto sm:flex-1 sm:justify-start">
        {data.days.map((d, i) => {
          const look = describe(d.code)
          return (
            <li key={d.date} className="flex flex-col items-center gap-1 text-sm">
              <span className="text-muted-foreground">{i ? new Date(`${d.date}T00:00`).toLocaleDateString("en-US", { weekday: "short" }) : "Today"}</span>
              <WeatherIcon look={look} label={look.text} className="-my-1.5 size-10" />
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

function WeatherIcon({ look, label = "", className }: { look: ReturnType<typeof describe>; label?: string; className: string }) {
  return (
    <>
      <img src={look.image} alt={label} className={cn("shrink-0 motion-reduce:hidden", className)} />
      <look.Still role={label ? "img" : undefined} aria-label={label || undefined} className={cn("hidden shrink-0 p-2 text-chart-1 motion-reduce:block", className)} />
    </>
  )
}

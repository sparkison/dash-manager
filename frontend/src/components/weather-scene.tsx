import type { CSSProperties } from "react"

import type { Sky } from "@/lib/weather"
import "./weather-scene.css"

/** The same "random" number every time, so nothing jumps when the page refreshes. */
const random = (i: number, salt: number) => {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453
  return x - Math.floor(x)
}
const between = (i: number, salt: number, low: number, high: number) => low + random(i, salt) * (high - low)
const many = (n: number, make: (i: number) => CSSProperties, className: string) =>
  Array.from({ length: n }, (_, i) => <span key={i} className={className} style={make(i)} />)

/** Behind the weather panel: what it's like outside. Only decoration, so it's hidden from screen readers. */
export function WeatherScene({ sky, day, strength }: { sky: Sky; day: boolean; strength: 1 | 2 | 3 }) {
  const wet = sky === "drizzle" || sky === "rain" || sky === "storm"
  const clouds = { clear: 0, partly: 3, overcast: 6, fog: 0, drizzle: 4, rain: 5, snow: 4, storm: 6 }[sky]
  const open = sky === "clear" || sky === "partly"
  return (
    <div aria-hidden className="weather-scene" data-sky={sky} data-night={!day || undefined}>
      {open && day && <span className="sun" />}
      {open && !day && many(sky === "clear" ? 45 : 22, star, "star")}
      {many(clouds, cloud, "cloud")}
      {sky === "fog" && many(5, mist, "mist")}
      {wet && many(sky === "drizzle" ? 30 : 30 + strength * 25, sky === "drizzle" ? drizzleDrop : rainDrop, "drop")}
      {sky === "snow" && many(20 + strength * 20, flake, "flake")}
      {sky === "storm" && <span className="flash" />}
    </div>
  )
}

// a negative delay starts it partway through, so it's already raining when the page opens
const falling = (i: number, fastest: number, slowest: number): CSSProperties => {
  const seconds = between(i, 2, fastest, slowest)
  return { left: `${between(i, 1, -2, 102)}%`, animationDuration: `${seconds}s`, animationDelay: `${-random(i, 3) * seconds}s` }
}
const rainDrop = (i: number) => ({ ...falling(i, 0.9, 1.6), "--length": `${between(i, 4, 12, 24)}px`, opacity: between(i, 5, 0.3, 0.9) }) as CSSProperties
const drizzleDrop = (i: number) => ({ ...falling(i, 2, 3.2), "--length": `${between(i, 4, 5, 9)}px`, opacity: between(i, 5, 0.3, 0.8) }) as CSSProperties
const flake = (i: number) =>
  ({
    ...falling(i, 9, 18),
    "--size": `${between(i, 4, 2.5, 6)}px`,
    "--sway": `${between(i, 6, -28, 28)}px`,
    opacity: between(i, 5, 0.4, 0.95),
  }) as CSSProperties
const star = (i: number): CSSProperties => ({
  left: `${random(i, 1) * 100}%`,
  top: `${random(i, 2) * 100}%`,
  scale: between(i, 3, 0.5, 1.3),
  animationDuration: `${between(i, 4, 4, 9)}s`,
  animationDelay: `${-random(i, 5) * 9}s`,
})
const cloud = (i: number): CSSProperties => {
  const seconds = between(i, 2, 90, 160)
  return {
    top: `${between(i, 1, -45, 15)}%`,
    width: `${between(i, 3, 180, 340)}px`,
    animationDuration: `${seconds}s`,
    // spread out evenly, so they don't bunch up
    animationDelay: `${(-seconds * (i + random(i, 4))) / 6}s`,
  }
}
const mist = (i: number): CSSProperties => ({
  top: `${i * 20 - 5}%`,
  animationDuration: `${between(i, 1, 24, 42)}s`,
  animationDelay: `${-random(i, 2) * 42}s`,
})

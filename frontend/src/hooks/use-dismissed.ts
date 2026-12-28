import { useState } from "react"

const KEY = "dismissed"

function read(): string[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]")
    return Array.isArray(kept) ? kept.filter((k) => typeof k === "string") : []
  } catch {
    return []
  }
}

/** Notices this browser has put away. The page can't change anything on the server, so they're kept here. */
export function useDismissed(): [Set<string>, (key: string) => void] {
  const [keys, setKeys] = useState(read)
  return [
    new Set(keys),
    (key) => {
      const next = [...keys.filter((k) => k !== key), key].slice(-200)
      setKeys(next)
      try {
        localStorage.setItem(KEY, JSON.stringify(next))
      } catch {
        // private browsing: gone until the page is reloaded
      }
    },
  ]
}

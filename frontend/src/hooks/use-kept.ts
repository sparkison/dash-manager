import { useState } from "react"

/** A choice this browser remembers. `check` turns down anything that no longer makes sense. */
export function useKept<T>(key: string, usual: T, check: (kept: unknown) => kept is T): [T, (value: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const kept: unknown = JSON.parse(localStorage.getItem(key) ?? "null")
      return check(kept) ? kept : usual
    } catch {
      return usual
    }
  })
  return [
    value,
    (next) => {
      setValue(next)
      try {
        localStorage.setItem(key, JSON.stringify(next))
      } catch {
        // private browsing: back to the usual when the page is reloaded
      }
    },
  ]
}

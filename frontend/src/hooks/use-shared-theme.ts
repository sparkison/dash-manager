import { useTheme } from "next-themes"
import { useEffect } from "react"

/** Light or dark is kept in a cookie: unlike localStorage, the public and admin pages share it despite their ports. */
const NAME = "dash_theme"
const STORED = "theme" // where next-themes keeps its own

const read = () => document.cookie.match(new RegExp(`(?:^|; )${NAME}=(light|dark)(?:;|$)`))?.[1]
const write = (theme: string) => {
  document.cookie = `${NAME}=${theme}; path=/; max-age=${365 * 86400}; samesite=lax`
}

/** Before the first render, so the page doesn't start in the wrong one. */
export function loadSharedTheme() {
  try {
    const shared = read()
    const own = localStorage.getItem(STORED)
    if (shared) localStorage.setItem(STORED, shared)
    else if (own === "light" || own === "dark") write(own)
  } catch {
    // storage is blocked: the page follows the system
  }
}

export function useSharedTheme() {
  const { resolvedTheme, setTheme } = useTheme()

  // changed on the other page while this one was open
  useEffect(() => {
    const sync = () => {
      const shared = read()
      if (shared && !document.hidden) setTheme(shared)
    }
    window.addEventListener("focus", sync)
    document.addEventListener("visibilitychange", sync)
    return () => {
      window.removeEventListener("focus", sync)
      document.removeEventListener("visibilitychange", sync)
    }
  }, [setTheme])

  const isDark = resolvedTheme === "dark"
  const toggle = () => {
    const next = isDark ? "light" : "dark"
    write(next)
    setTheme(next)
  }
  return { isDark, toggle }
}

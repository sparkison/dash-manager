/** "5 minutes ago", or the date once it's more than a week. */
export function ago(seconds: number, now = Date.now() / 1000): string {
  const passed = Math.max(0, now - seconds)
  if (passed < 60) return "just now"
  const relative = new Intl.RelativeTimeFormat("en-US", { numeric: "auto" })
  if (passed < 3600) return relative.format(-Math.floor(passed / 60), "minute")
  if (passed < 86400) return relative.format(-Math.floor(passed / 3600), "hour")
  if (passed < 7 * 86400) return relative.format(-Math.floor(passed / 86400), "day")
  return new Date(seconds * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" })
}

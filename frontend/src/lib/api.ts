import { toast } from "sonner"

import type { CardWidth } from "@/lib/layout"

export type Session = {
  admin: boolean
  authenticated: boolean
  /** What it's called on both pages */
  title?: string
  /** From the public page: where the admin one is. Null away from home. */
  admin_url?: string | null
  /** From the admin page: where the public one is */
  public_url?: string
}
export type Notice = { id: string; level: "info" | "warning"; text: string }
/** A hidden one is shown as dots until it’s selected. Apps from before that leave it out. */
export type Stat = { label: string; value: string; hidden?: boolean }

export type Dashboard = {
  id: string
  name: string
  description: string
  version: string
  width?: CardWidth
  /** What its card glows in, as "#e58325". Null takes it from the logo. */
  color?: string | null
  /** Changes along with its logo */
  icon?: string
  online: boolean
  /** Null when it has no address that works where this visitor is */
  url: string | null
  /** When the app last gave its summary, in seconds. Null without one, or when it isn't shared with this visitor. */
  as_of: number | null
  stats: Stat[]
  notices: Notice[]
  recent: { at: number; text: string }[]
}
export type Place = { name: string; region: string; country_code: string; latitude: number; longitude: number }
export type Weather = {
  /** Null away from home */
  place: string | null
  temperature: number
  /** WMO weather code */
  code: number
  is_day: boolean
  /** Today and the days after */
  days: { date: string; code: number; high: number; low: number }[]
  wet_unit: "in" | "mm"
  /** Rain and melted snow in the last 7 days, and expected in the days shown */
  wet_past: number
  wet_ahead: number
}
export type Share = "home" | "everywhere" | "nobody"
export type CalendarColor = "blue" | "green" | "purple" | "orange" | "pink" | "teal" | "red" | "yellow"
export type LinkedCalendar = { id: string; name: string; color: CalendarColor }
export type CalendarEvent = {
  /** Only for one that was added here, and only at home: it can be changed on the admin page */
  id: string | null
  title: string
  /** Empty away from home */
  location: string
  /** A day ("2026-12-28") when it's all day, else a time in UTC. The end isn't part of it. */
  start: string
  end: string
  all_day: boolean
  /** Everyone's it is in */
  calendars: string[]
}
/** `years`: the first and last there are events for */
export type Calendar = { calendars: LinkedCalendar[]; years: [number, number]; events: CalendarEvent[] }
export type Repeat = "never" | "day" | "week" | "2weeks" | "month" | "year"
/** An event as it was filled in: days, or times on the clock in `timezone` */
export type AddedEvent = {
  id: string
  title: string
  location: string
  all_day: boolean
  start: string
  /** When it's all day, this day is part of it */
  end: string
  timezone: string
  repeat: Repeat
  until: string | null
  /** Empty for the household */
  calendars: string[]
}
/** For the admin page. The link itself stays on the server. */
export type CalendarDetails = LinkedCalendar & { host: string; at: number | null; error: string | null }
export type AppSetting = {
  key: string
  label: string
  type: "text" | "password" | "number" | "boolean"
  default: string
  help: string
  /** Empty for a password: only `is_set` says there is one */
  value: string
  is_set: boolean
}
export type PasswordMode = "none" | "shared" | "own"
export type ManagedApp = {
  id: string
  name: string
  description: string
  repo: string | null
  version: string
  port: number
  enabled: boolean
  state: "running" | "starting" | "failed" | "stopped"
  error: string | null
  started_at: number | null
  update: { version: string; page: string | null } | null
  password_mode: PasswordMode
  has_password: boolean
  private: boolean
  can_be_private: boolean
  share: Share
  /** Where it opens at home */
  url: string
  icon?: string
  /** Whether its logo was uploaded */
  custom_icon?: boolean
  settings: AppSetting[]
}
export type ServiceKind = "link" | "mealie" | "audiobookshelf"
/** Something that runs elsewhere. Its key stays on the server. */
export type Service = {
  id: string
  kind: ServiceKind
  name: string
  description: string
  /** What its card opens */
  url: string
  /** Where dash-manager reads it, often the same */
  address: string
  has_key: boolean
  share: Share
  online: boolean
  at: number | null
  error: string | null
  version: string
  icon?: string
  /** Whether its logo was uploaded */
  custom_icon?: boolean
}
/** An empty key keeps the one it has */
export type ServiceFields = Pick<Service, "kind" | "name" | "description" | "url" | "address" | "share"> & { key: string }
export type Job = { id: string; app: string | null; title: string; step: string; running: boolean; error: string | null }
export type Access = { team: string; audience: string }
export type Manager = {
  apps: ManagedApp[]
  services?: Service[]
  /** The ids of both, as they are on the dashboards page */
  order?: string[]
  /** How wide their cards are, for those where it was chosen */
  widths?: Record<string, CardWidth>
  /** The colors that were chosen for them */
  colors?: Record<string, string>
  job: Job | null
  /** Empty for the usual one */
  title?: string
  lan_host: string
  place: Place | null
  calendars?: CalendarDetails[]
  calendar_share?: Share
  events?: AddedEvent[]
  has_shared_password: boolean
  /** Cloudflare’s login. Both empty without it */
  access?: Access
  checked_at: number | null
  owners: string[]
}
/** null leaves a password as it is */
export type AppConfig = {
  port: number
  password_mode: PasswordMode
  password: string | null
  private: boolean
  share: Share
  options: Record<string, string | null>
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const file = body instanceof Blob
  const res = await fetch(`/api/${path}`, {
    method,
    headers: body === undefined || file ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : file ? body : JSON.stringify(body),
  })
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === "string" ? detail : (detail?.[0]?.msg ?? `The server answered ${res.status}`))
  }
  return data as T
}

export const iconUrl = (app: { id: string; version: string; icon?: string }) => `/api/dashboards/${app.id}/icon?v=${encodeURIComponent(`${app.version} ${app.icon ?? ""}`.trim())}`

export const api = {
  session: () => request<Session>("session"),
  logIn: (password: string) => request<Session>("session", "POST", { password }),
  logOut: () => request<Session>("session", "DELETE"),
  dashboards: () => request<Dashboard[]>("dashboards"),
  weather: () => request<Weather | null>("weather"),
  /** The days from `start` up to `end` */
  calendar: (start: string, end: string) => request<Calendar | null>(`calendar?start=${start}&end=${end}`),
  saveEvent: ({ id, ...e }: Omit<AddedEvent, "id"> & { id: string | null }) =>
    id ? request(`events/${id}`, "PUT", e) : request("events", "POST", e),
  removeEvent: (id: string) => request(`events/${id}`, "DELETE"),
  /** An empty link keeps the one it has */
  saveCalendar: ({ id, ...c }: { id: string | null; name: string; color: CalendarColor; url: string }) =>
    id ? request(`calendars/${id}`, "PUT", c) : request("calendars", "POST", c),
  removeCalendar: (id: string) => request(`calendars/${id}`, "DELETE"),
  shareCalendar: (share: Share) => request("calendar-share", "PUT", { share }),
  /** A new one gets its logo and color after it's there */
  saveService: async ({ id, logo, color, ...s }: ServiceFields & { id: string | null; logo: Blob | null; color: string | null }) => {
    if (id) return request(`services/${id}`, "PUT", s)
    const added = await request<{ id: string }>("services", "POST", s)
    if (logo) await api.setIcon({ id: added.id, logo }).catch((e: Error) => toast.error(`It’s linked, but its logo wasn’t saved: ${e.message}`))
    if (color) await api.setColor({ id: added.id, color }).catch((e: Error) => toast.error(`It’s linked, but its color wasn’t saved: ${e.message}`))
  },
  /** Null goes back to its own */
  setIcon: ({ id, logo }: { id: string; logo: Blob | null }) => (logo ? request(`icons/${id}`, "PUT", logo) : request(`icons/${id}`, "DELETE")),
  removeService: (id: string) => request(`services/${id}`, "DELETE"),
  places: (q: string) => request<Place[]>(`places?q=${encodeURIComponent(q)}`),
  setPlace: (place: Place | null) => (place ? request("place", "PUT", place) : request("place", "DELETE")),
  manager: () => request<Manager>("manager"),
  install: (repo: string) => request("apps", "POST", { repo }),
  installFile: (file: File) => request("apps/file", "POST", file),
  update: (id: string) => request(`apps/${id}/update`, "POST"),
  control: ({ id, action }: { id: string; action: "start" | "stop" | "restart" }) => request(`apps/${id}/${action}`, "POST"),
  configure: ({ id, config }: { id: string; config: AppConfig }) => request(`apps/${id}`, "PUT", config),
  uninstall: (id: string) => request(`apps/${id}`, "DELETE"),
  setOrder: (ids: string[]) => request("order", "PUT", { ids }),
  /** Null goes back to its logo's */
  setColor: ({ id, color }: { id: string; color: string | null }) => request(`colors/${id}`, "PUT", { color }),
  setWidth: ({ id, width }: { id: string; width: CardWidth }) => request(`widths/${id}`, "PUT", { width }),
  log: (id: string) => request<{ lines: string[] }>(`apps/${id}/log`),
  checkUpdates: () => request<{ problems: string[] }>("updates/check", "POST"),
  saveAccess: (a: Access) => request("access", "PUT", a),
  saveSettings: (s: { title: string; lan_host: string; shared_password: string | null }) => request("settings", "PUT", s),
}

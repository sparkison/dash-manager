export type Session = { admin: boolean; authenticated: boolean }
export type Dashboard = { id: string; name: string; description: string; version: string; online: boolean; url: string }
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
  settings: AppSetting[]
}
export type Job = { id: string; app: string | null; title: string; step: string; running: boolean; error: string | null }
export type Manager = {
  apps: ManagedApp[]
  job: Job | null
  lan_host: string
  has_shared_password: boolean
  checked_at: number | null
  public_port: number
  owners: string[]
}
/** null leaves a password as it is */
export type AppConfig = {
  port: number
  password_mode: PasswordMode
  password: string | null
  private: boolean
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

export const iconUrl = (app: { id: string; version: string }) => `/api/dashboards/${app.id}/icon?v=${encodeURIComponent(app.version)}`

export const api = {
  session: () => request<Session>("session"),
  logIn: (password: string) => request<Session>("session", "POST", { password }),
  logOut: () => request<Session>("session", "DELETE"),
  dashboards: () => request<Dashboard[]>("dashboards"),
  manager: () => request<Manager>("manager"),
  install: (repo: string) => request("apps", "POST", { repo }),
  installFile: (file: File) => request("apps/file", "POST", file),
  update: (id: string) => request(`apps/${id}/update`, "POST"),
  control: ({ id, action }: { id: string; action: "start" | "stop" | "restart" }) => request(`apps/${id}/${action}`, "POST"),
  configure: ({ id, config }: { id: string; config: AppConfig }) => request(`apps/${id}`, "PUT", config),
  uninstall: (id: string) => request(`apps/${id}`, "DELETE"),
  log: (id: string) => request<{ lines: string[] }>(`apps/${id}/log`),
  checkUpdates: () => request<{ problems: string[] }>("updates/check", "POST"),
  saveSettings: (s: { lan_host: string; shared_password: string | null }) => request("settings", "PUT", s),
}

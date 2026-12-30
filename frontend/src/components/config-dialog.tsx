import { useState } from "react"
import { toast } from "sonner"

import { ColorField } from "@/components/color-field"
import { LogoField } from "@/components/logo-field"
import { Button } from "@/components/ui/button"
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { useChange } from "@/hooks/use-data"
import { api, type ManagedApp, type Manager, type PasswordMode, type Share } from "@/lib/api"

export function ConfigDialog({ app, manager, busy, onClose }: { app: ManagedApp; manager: Manager; busy: boolean; onClose: () => void }) {
  const [port, setPort] = useState(String(app.port))
  const [mode, setMode] = useState<PasswordMode>(app.password_mode)
  const [password, setPassword] = useState("")
  const [isPrivate, setPrivate] = useState(app.private)
  const [share, setShare] = useState<Share>(app.share)
  const [options, setOptions] = useState<Record<string, string>>(() => Object.fromEntries(app.settings.map((s) => [s.key, s.value])))
  const [removing, setRemoving] = useState(false)
  const save = useChange(api.configure, () => {
    toast.success(`Saved. ${app.name} is using it now.`)
    onClose()
  })
  const uninstall = useChange(api.uninstall, () => {
    toast.success(`${app.name} was uninstalled. Its data is still in apps/${app.id}.`)
    onClose()
  })

  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{app.name} settings</DialogTitle>
          <DialogDescription>Saving restarts the app.</DialogDescription>
        </DialogHeader>
        <DialogBody>
          <LogoField item={app} />
          <ColorField id={app.id} value={manager.colors?.[app.id] ?? null} />
          <form
            id="config"
            className="flex flex-col gap-4"
            onSubmit={(e) => {
              e.preventDefault()
              save.mutate({
                id: app.id,
                config: {
                  port: Number(port),
                  password_mode: mode,
                  password: password || null,
                  private: mode !== "none" && isPrivate,
                  share,
                  // an empty password field means it wasn't touched
                  options: Object.fromEntries(app.settings.map((s) => [s.key, s.type === "password" && !options[s.key] ? null : options[s.key]])),
                },
              })
            }}
          >
            <div className="flex flex-col gap-2">
              <Label htmlFor="port">Port</Label>
              <Input id="port" type="number" min={1024} max={65535} required value={port} onChange={(e) => setPort(e.target.value)} />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="mode">Password for making changes</Label>
              <Select value={mode} onValueChange={(v) => setMode(v as PasswordMode)}>
                <SelectTrigger id="mode" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">None: anyone at home can edit</SelectItem>
                  <SelectItem value="shared" disabled={!manager.has_shared_password}>
                    The shared password
                  </SelectItem>
                  <SelectItem value="own">Its own password</SelectItem>
                </SelectContent>
              </Select>
              {mode === "none" && <p className="text-sm text-muted-foreground">Without one, it only opens at home.</p>}
              {mode === "own" && (
                <Input
                  type="password"
                  autoComplete="new-password"
                  aria-label="Password"
                  placeholder={app.has_password ? "Leave empty to keep the current one" : "Password"}
                  required={!app.has_password}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              )}
            </div>
            {app.can_be_private && mode !== "none" && (
              <div className="flex items-center justify-between gap-4">
                <Label htmlFor="private">Ask for it before showing anything</Label>
                <Switch id="private" checked={isPrivate} onCheckedChange={setPrivate} />
              </div>
            )}
            <div className="flex flex-col gap-2">
              <Label htmlFor="share">Numbers and notices on the dashboards page</Label>
              <Select value={share} onValueChange={(v) => setShare(v as Share)}>
                <SelectTrigger id="share" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="home">Only at home</SelectItem>
                  <SelectItem value="everywhere">Everywhere, also through the tunnel</SelectItem>
                  <SelectItem value="nobody">Hidden</SelectItem>
                </SelectContent>
              </Select>
              {share !== "nobody" && mode !== "none" && isPrivate && (
                <p className="text-sm text-muted-foreground">The app asks for a password before showing anything, but that page doesn’t.</p>
              )}
            </div>
            {app.settings.map((s) => {
              const set = (value: string) => setOptions((o) => ({ ...o, [s.key]: value }))
              return (
                <div key={s.key} className={s.type === "boolean" ? "flex flex-row-reverse flex-wrap items-center justify-between gap-2" : "flex flex-col gap-2"}>
                  {s.type === "boolean" ? (
                    <Switch id={s.key} checked={options[s.key] === "true"} onCheckedChange={(on) => set(String(on))} />
                  ) : null}
                  <Label htmlFor={s.key}>{s.label}</Label>
                  {s.type !== "boolean" && (
                    <Input
                      id={s.key}
                      type={s.type}
                      step="any"
                      autoComplete="off"
                      placeholder={s.type === "password" && s.is_set ? "Leave empty to keep the current one" : s.default}
                      value={options[s.key]}
                      onChange={(e) => set(e.target.value)}
                    />
                  )}
                  {s.help && <p className="w-full text-sm text-muted-foreground">{s.help}</p>}
                </div>
              )
            })}
          </form>
        </DialogBody>
        <DialogFooter className="sm:justify-between">
          {removing ? (
            <div className="flex flex-wrap items-center gap-2 text-sm">
              Uninstall? Its data is kept.
              <Button variant="destructive" size="sm" disabled={busy || uninstall.isPending} onClick={() => uninstall.mutate(app.id)}>
                Uninstall
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setRemoving(false)}>
                Cancel
              </Button>
            </div>
          ) : (
            <>
              <Button variant="ghost" onClick={() => setRemoving(true)}>
                Uninstall
              </Button>
              <Button type="submit" form="config" disabled={busy || save.isPending}>
                Save and restart
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

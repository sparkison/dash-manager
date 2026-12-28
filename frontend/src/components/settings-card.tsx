import { useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useChange } from "@/hooks/use-data"
import { api, type Manager } from "@/lib/api"

export function SettingsCard({ manager, busy }: { manager: Manager; busy: boolean }) {
  const qc = useQueryClient()
  const [title, setTitle] = useState(manager.title ?? "")
  const [host, setHost] = useState(manager.lan_host)
  const [password, setPassword] = useState("")
  const save = useChange(api.saveSettings, () => {
    setPassword("")
    qc.invalidateQueries({ queryKey: ["session"] }) // the header's name comes from there
    toast.success("Saved")
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Settings</CardTitle>
        <CardDescription>For this page, the dashboards page and every app.</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate({ title, lan_host: host, shared_password: password || null })
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="title">Name</Label>
            <Input id="title" placeholder="Dashboards" maxLength={40} value={title} onChange={(e) => setTitle(e.target.value)} />
            <p className="text-sm text-muted-foreground">Shown at the top of both pages, also through the tunnel.</p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="lan-host">This server’s address at home</Label>
            <Input id="lan-host" placeholder="192.168.1.50" value={host} onChange={(e) => setHost(e.target.value)} />
            <p className="text-sm text-muted-foreground">Used for the links to each app.</p>
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="shared-password">Shared password</Label>
            <Input
              id="shared-password"
              type="password"
              autoComplete="new-password"
              placeholder={manager.has_shared_password ? "Leave empty to keep the current one" : "Not set"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <p className="text-sm text-muted-foreground">For the apps you choose. Changing it restarts them and asks everyone for the new one.</p>
          </div>
          <Button type="submit" className="self-start" disabled={busy || save.isPending}>
            Save
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

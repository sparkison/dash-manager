import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useChange } from "@/hooks/use-data"
import { type Access, api } from "@/lib/api"

/** Without this, the tunnel only shows the dashboards page. With it, everything there needs Cloudflare's login. */
export function AccessCard({ access }: { access: Access }) {
  const [team, setTeam] = useState(access.team)
  const [audience, setAudience] = useState(access.audience)
  const save = useChange(api.saveAccess, () => toast.success(team ? "Saved. The apps open away from home now." : "Saved. The apps only open at home now."))
  const half = !team.trim() !== !audience.trim()
  return (
    <Card>
      <CardHeader>
        <CardTitle>Away from home</CardTitle>
        <CardDescription>
          Opens the apps through your Cloudflare tunnel, for anyone Cloudflare Access lets in. Every request is checked here too. Without this, they only open at home.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault()
            save.mutate({ team, audience })
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor="team">Team name</Label>
            <Input id="team" autoComplete="off" autoCapitalize="none" spellCheck={false} placeholder="your-team.cloudflareaccess.com" value={team} onChange={(e) => setTeam(e.target.value)} />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="audience">Application audience (AUD) tag</Label>
            <Input id="audience" autoComplete="off" spellCheck={false} placeholder="64 letters and digits" value={audience} onChange={(e) => setAudience(e.target.value)} />
            <p className="text-sm text-muted-foreground">In Cloudflare’s Zero Trust, under the Access application’s additional settings. Empty both to turn this off.</p>
          </div>
          <Button type="submit" className="self-start" disabled={half || save.isPending}>
            Save
          </Button>
        </form>
      </CardContent>
    </Card>
  )
}

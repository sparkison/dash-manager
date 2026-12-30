import { ChefHat, Headphones, Loader2, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { ColorField } from "@/components/color-field"
import { LogoField, type Placeholder } from "@/components/logo-field"
import { Button } from "@/components/ui/button"
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useChange } from "@/hooks/use-data"
import { api, type Service, type ServiceFields, type ServiceKind, type Share } from "@/lib/api"

const KINDS: Record<ServiceKind, { label: string; name: string; description: string; url: string; address: string; key?: string; logo?: Placeholder }> = {
  mealie: {
    label: "Mealie",
    name: "Mealie",
    description: "Recipes and meal plans",
    url: "https://mealie.example.com",
    address: "http://192.168.1.50:9925",
    logo: { icon: ChefHat, color: "#e58325" },
    key: "In Mealie, open your profile, then “Manage Your API Tokens”, and make one for dash-manager. Its meal plan and shopping lists are those of your household.",
  },
  audiobookshelf: {
    label: "Audiobookshelf",
    name: "Audiobookshelf",
    description: "Audiobooks and podcasts",
    url: "https://books.example.com",
    address: "http://192.168.1.50:13378",
    logo: { icon: Headphones, color: "#cd9d49" },
    key: "In Audiobookshelf, open Settings, then “API Keys”, and make one that acts for an admin account. Others can’t see who’s listening.",
  },
  link: { label: "Something else, just a link", name: "", description: "What it’s for", url: "https://example.com", address: "http://192.168.1.50:8080" },
}

/** Links a service, or changes one. It's tried before it's saved. */
export function ServiceDialog({ service, color: saved, onClose }: { service: Service | null; color?: string; onClose: () => void }) {
  const [fields, setFields] = useState<ServiceFields>({
    kind: service?.kind ?? "mealie",
    name: service?.name ?? KINDS.mealie.name,
    description: service?.description ?? "",
    url: service?.url ?? "",
    address: service && service.address !== service.url ? service.address : "",
    key: "",
    share: service?.share ?? "home",
  })
  const [logo, setLogo] = useState<Blob | null>(null)
  // for a new one: undefined follows the kind, null is the logo's
  const [picked, setPicked] = useState<string | null>()
  const [sure, setSure] = useState(false)
  const set = (change: Partial<ServiceFields>) => setFields((f) => ({ ...f, ...change }))
  const kind = KINDS[fields.kind]
  const color = picked === undefined ? (kind.logo?.color ?? null) : picked
  const save = useChange(api.saveService, () => {
    toast.success(service ? "Saved" : `${fields.name.trim()} is linked`)
    onClose()
  })
  const remove = useChange(api.removeService, onClose)
  const ready = fields.name.trim() && fields.url.trim() && (!kind.key || service?.has_key || fields.key.trim())
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form
          className="contents"
          onSubmit={(e) => {
            e.preventDefault()
            if (ready) save.mutate({ id: service?.id ?? null, logo, color, ...fields })
          }}
        >
          <DialogHeader>
            <DialogTitle>{service ? `${service.name} settings` : "Link a service"}</DialogTitle>
            <DialogDescription>{kind.key ? "It’s only read, never changed." : "Its card shows whether it’s online."}</DialogDescription>
          </DialogHeader>
          <DialogBody>
            {!service && (
              <div className="flex flex-col gap-2">
                <Label htmlFor="service-kind">Service</Label>
                <Select
                  value={fields.kind}
                  // the name follows, unless it was changed
                  onValueChange={(v) => set({ kind: v as ServiceKind, ...(fields.name === kind.name && { name: KINDS[v as ServiceKind].name }) })}
                >
                  <SelectTrigger id="service-kind" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(KINDS).map(([value, k]) => (
                      <SelectItem key={value} value={value}>
                        {k.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
            <LogoField item={service} picked={logo} onPick={setLogo} placeholder={kind.logo} />
            <ColorField id={service?.id ?? null} value={service ? (saved ?? null) : color} suggested={kind.logo?.color} onPick={setPicked} />
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="flex flex-col gap-2">
                <Label htmlFor="service-name">Name</Label>
                <Input id="service-name" maxLength={40} value={fields.name} onChange={(e) => set({ name: e.target.value })} />
              </div>
              <div className="flex flex-col gap-2">
                <Label htmlFor="service-description">Description</Label>
                <Input id="service-description" maxLength={80} placeholder={kind.description} value={fields.description} onChange={(e) => set({ description: e.target.value })} />
              </div>
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="service-url">Address its card opens</Label>
              <Input id="service-url" inputMode="url" autoComplete="off" spellCheck={false} placeholder={kind.url} value={fields.url} onChange={(e) => set({ url: e.target.value })} />
              <p className="text-sm text-muted-foreground">Use its public address if it has one. A home address only opens at home.</p>
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="service-address">Address to read it from, if that’s another one</Label>
              <Input id="service-address" inputMode="url" autoComplete="off" spellCheck={false} placeholder={kind.address} value={fields.address} onChange={(e) => set({ address: e.target.value })} />
              <p className="text-sm text-muted-foreground">Its home address keeps working when the internet is down. It’s never shown to visitors from outside.</p>
            </div>
            {kind.key && (
              <>
                <div className="flex flex-col gap-2">
                  <Label htmlFor="service-key">Key</Label>
                  <Input
                    id="service-key"
                    type="password"
                    autoComplete="new-password"
                    placeholder={service?.has_key ? "Leave empty to keep the current one" : ""}
                    value={fields.key}
                    onChange={(e) => set({ key: e.target.value })}
                  />
                  <p className="text-sm text-muted-foreground">{kind.key} It’s kept on the server and not shown again.</p>
                </div>
                <div className="flex flex-col gap-2">
                  <Label htmlFor="service-share">Numbers and notices on the dashboards page</Label>
                  <Select value={fields.share} onValueChange={(v) => set({ share: v as Share })}>
                    <SelectTrigger id="service-share" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="home">Only at home</SelectItem>
                      <SelectItem value="everywhere">Everywhere, also through the tunnel</SelectItem>
                      <SelectItem value="nobody">Hidden</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </>
            )}
          </DialogBody>
          <DialogFooter>
            {service && (
              <Button type="button" variant="destructive" className="sm:mr-auto" disabled={remove.isPending} onClick={() => (sure ? remove.mutate(service.id) : setSure(true))}>
                <Trash2 /> {sure ? "Really unlink it" : "Unlink"}
              </Button>
            )}
            <Button type="submit" disabled={!ready || save.isPending}>
              {save.isPending && <Loader2 className="animate-spin" />} {service ? "Save" : "Link it"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

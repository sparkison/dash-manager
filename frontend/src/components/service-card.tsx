import { Settings2 } from "lucide-react"
import { useState } from "react"

import { ServiceDialog } from "@/components/service-dialog"
import { SortableCard } from "@/components/sortable-card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { iconUrl, type Service } from "@/lib/api"

/** A service that runs elsewhere, among the apps on the admin page. */
export function ServiceCard({ service, color, movable }: { service: Service; color?: string; movable: boolean }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <SortableCard id={service.id} name={service.name} movable={movable}>
        <img src={iconUrl(service)} alt="" className="size-10 rounded-[22%] object-cover" />
        <div className="flex min-w-48 flex-1 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{service.name}</h2>
            {/* neither yet, just after it was added */}
            {(service.online || service.error) && (
              <Badge variant={service.online ? "secondary" : "destructive"}>{service.online ? "Online" : "Offline"}</Badge>
            )}
            {service.version && (
              <Badge variant="outline" className="tabular-nums" title="Its version">
                {service.version}
              </Badge>
            )}
          </div>
          <p className="text-sm break-all text-muted-foreground">
            <a href={service.url} target="_blank" rel="noreferrer" className="underline underline-offset-2 hover:text-foreground">
              {service.url.replace(/^https?:\/\//, "")}
            </a>
          </p>
          {service.error && <p className="text-sm break-words text-destructive">{service.error}</p>}
        </div>
        <Button variant="outline" size="sm" onClick={() => setOpen(true)}>
          <Settings2 /> Settings
        </Button>
      </SortableCard>
      {open && <ServiceDialog service={service} color={color} onClose={() => setOpen(false)} />}
    </>
  )
}

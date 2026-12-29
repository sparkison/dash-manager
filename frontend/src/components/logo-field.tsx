import { ImageUp, Loader2, type LucideIcon } from "lucide-react"
import { useEffect, useMemo, useRef } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { useChange } from "@/hooks/use-data"
import { api, iconUrl } from "@/lib/api"
import { asLogo } from "@/lib/picture"

/** Stands in for a service's own logo until it's linked, when dash-manager fetches the real one. */
export type Placeholder = { icon: LucideIcon; color: string }

type Item = { id: string; name: string; version: string; icon?: string; custom_icon?: boolean }

/** The logo of an app or a service, changed right away. One that isn't there yet keeps it in `picked` until it is. */
export function LogoField({ item, picked, onPick, placeholder }: { item: Item | null; picked?: Blob | null; onPick?: (logo: Blob | null) => void; placeholder?: Placeholder }) {
  const file = useRef<HTMLInputElement>(null)
  const change = useChange(api.setIcon, () => toast.success("Logo changed"))
  const preview = useMemo(() => (picked ? URL.createObjectURL(picked) : null), [picked])
  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview])
  const src = item ? iconUrl(item) : preview
  const set = (logo: Blob | null) => (item ? change.mutate({ id: item.id, logo }) : onPick?.(logo))
  return (
    <div role="group" aria-label="Logo" className="flex items-center gap-3">
      {src ? (
        <img src={src} alt="Logo" className="size-12 rounded-[22%] object-cover" />
      ) : placeholder ? (
        <span className="flex size-12 shrink-0 items-center justify-center rounded-[22%] text-white" style={{ backgroundColor: placeholder.color }}>
          <placeholder.icon className="size-7" aria-hidden />
        </span>
      ) : (
        <span className="flex size-12 items-center justify-center rounded-[22%] border border-dashed text-muted-foreground">
          <ImageUp className="size-5" />
        </span>
      )}
      <div className="flex flex-1 flex-col gap-1.5">
        <div className="flex flex-wrap gap-2">
          <input
            ref={file}
            type="file"
            accept="image/*"
            aria-label="Logo file"
            className="hidden"
            onChange={(e) => {
              const chosen = e.target.files?.[0]
              e.target.value = ""
              if (chosen) asLogo(chosen).then(set, (error: Error) => toast.error(error.message))
            }}
          />
          <Button type="button" variant="outline" size="sm" disabled={change.isPending} onClick={() => file.current?.click()}>
            {change.isPending ? <Loader2 className="animate-spin" /> : <ImageUp />} Upload a logo
          </Button>
          {(item ? item.custom_icon : picked) && (
            <Button type="button" variant="ghost" size="sm" disabled={change.isPending} onClick={() => set(null)}>
              Use its own
            </Button>
          )}
        </div>
        {!item && !picked && <p className="text-sm text-muted-foreground">{placeholder ? "A stand-in: its own logo comes once it’s linked." : "Without one, it gets the service’s own logo."}</p>}
      </div>
    </div>
  )
}

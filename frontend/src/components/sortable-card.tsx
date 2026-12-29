import { useSortable } from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { useQueryClient } from "@tanstack/react-query"
import { GripVertical } from "lucide-react"
import type { ReactNode } from "react"

import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { useChange, useManager } from "@/hooks/use-data"
import { api, type Manager } from "@/lib/api"
import type { CardWidth } from "@/lib/layout"
import { cn } from "@/lib/utils"

/** One row on the admin page, with a handle to drag it by when there's something to move it past. */
export function SortableCard({ id, name, movable, children }: { id: string; name: string; movable: boolean; children: ReactNode }) {
  const drag = useSortable({ id })
  return (
    <Card
      ref={drag.setNodeRef}
      style={{ transform: CSS.Translate.toString(drag.transform), transition: drag.transition }}
      className={cn(drag.isDragging && "relative z-10 shadow-lg ring-2 ring-ring")}
    >
      <CardContent className="flex flex-wrap items-center gap-4">
        {movable && (
          <Button
            ref={drag.setActivatorNodeRef}
            variant="ghost"
            size="icon-sm"
            className="-mx-2 cursor-grab touch-none text-muted-foreground active:cursor-grabbing"
            {...drag.attributes}
            {...drag.listeners}
            aria-label={`Move ${name}`}
          >
            <GripVertical />
          </Button>
        )}
        {children}
        {movable && <Width id={id} name={name} />}
      </CardContent>
    </Card>
  )
}

const WIDTHS: Record<CardWidth, string> = { normal: "Normal width", half: "Half a row", wide: "Two thirds", full: "Full row" }

/** How wide its card is on the dashboards page. */
function Width({ id, name }: { id: string; name: string }) {
  const qc = useQueryClient()
  const { data } = useManager()
  const save = useChange(api.setWidth)
  const choose = async (width: CardWidth) => {
    qc.setQueryData<Manager>(["manager"], (m) => m && { ...m, widths: { ...m.widths, [id]: width } })
    await qc.cancelQueries({ queryKey: ["manager"] }, { revert: false })
    save.mutate({ id, width })
  }
  return (
    <Select value={data?.widths?.[id] ?? "normal"} onValueChange={(v) => void choose(v as CardWidth)}>
      <SelectTrigger size="sm" className="w-36" aria-label={`Width of ${name} on the dashboards page`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {Object.entries(WIDTHS).map(([value, label]) => (
          <SelectItem key={value} value={value}>
            {label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

import { useMutation } from "@tanstack/react-query"
import { Loader2, MapPin, Search, X } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { useChange } from "@/hooks/use-data"
import { api, type Place } from "@/lib/api"

const placeName = (p: Place) => [p.name, p.region].filter(Boolean).join(", ")

export function PlaceCard({ place }: { place: Place | null }) {
  const [q, setQ] = useState("")
  const search = useMutation({ mutationFn: api.places, onError: (e) => toast.error(e.message) })
  const save = useChange(api.setPlace, () => {
    setQ("")
    search.reset()
  })
  return (
    <Card>
      <CardHeader>
        <CardTitle>Weather</CardTitle>
        <CardDescription>Shown on the dashboards page. Only the town is sent to the weather service, Open-Meteo.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {place ? (
          <div className="flex items-center gap-2 text-sm">
            <MapPin className="size-4 shrink-0 text-muted-foreground" />
            <span className="min-w-0 flex-1 truncate">{placeName(place)}</span>
            <Button variant="ghost" size="icon-sm" aria-label="Remove the town" disabled={save.isPending} onClick={() => save.mutate(null)}>
              <X />
            </Button>
          </div>
        ) : (
          <>
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (q.trim().length > 1) search.mutate(q.trim())
              }}
            >
              <Input aria-label="Town or ZIP code" placeholder="Town or ZIP code" value={q} onChange={(e) => setQ(e.target.value)} />
              <Button type="submit" variant="outline" disabled={q.trim().length < 2 || search.isPending}>
                {search.isPending ? <Loader2 className="animate-spin" /> : <Search />} Find
              </Button>
            </form>
            {search.data && (
              <ul aria-label="Towns found" className="max-h-44 overflow-y-auto rounded-lg border p-1">
                {!search.data.length && <li className="px-2 py-1.5 text-sm text-muted-foreground">No town found. Try the ZIP code.</li>}
                {search.data.map((p) => (
                  <li key={`${p.latitude},${p.longitude}`}>
                    <Button variant="ghost" size="sm" className="w-full justify-start" disabled={save.isPending} onClick={() => save.mutate(p)}>
                      {placeName(p)}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}

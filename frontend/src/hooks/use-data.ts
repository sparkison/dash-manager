import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { toast } from "sonner"

import { api } from "@/lib/api"

export const useSession = () => useQuery({ queryKey: ["session"], queryFn: api.session })
export const useDashboards = () => useQuery({ queryKey: ["dashboards"], queryFn: api.dashboards, refetchInterval: 15_000 })
export const useWeather = () => useQuery({ queryKey: ["weather"], queryFn: api.weather, refetchInterval: 5 * 60_000 })
/** The days from `start` up to `end`. What was shown before stays until they're in. */
export const useCalendar = (start: string, end: string) =>
  useQuery({ queryKey: ["calendar", start, end], queryFn: () => api.calendar(start, end), refetchInterval: 60_000, placeholderData: keepPreviousData })
/** Asks more often while something is happening. */
export const useManager = () =>
  useQuery({
    queryKey: ["manager"],
    queryFn: api.manager,
    refetchInterval: ({ state: { data } }) => (data?.job?.running || data?.apps.some((a) => a.state === "starting") ? 1000 : 10_000),
  })

/** Something done on the admin page: refreshes it after, and says so when it fails. */
export function useChange<V, R>(change: (v: V) => Promise<R>, onDone?: (r: R) => void) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: change,
    onSuccess: (r) => onDone?.(r),
    onError: (e: Error) => toast.error(e.message),
    onSettled: () => qc.invalidateQueries({ queryKey: ["manager"] }),
  })
}

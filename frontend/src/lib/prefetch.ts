import { useQueryClient, type QueryKey } from '@tanstack/react-query'

type Opts = { queryKey: QueryKey; queryFn: () => Promise<unknown> }

/** Handlers that warm a page's data and its route chunk on hover, touch (pointerenter fires
 *  before the tap) or keyboard focus. prefetchQuery skips fresh data, so repeats are free. */
export function usePrefetch(chunk: () => Promise<unknown>) {
  const qc = useQueryClient()
  return (opts: Opts) => {
    const go = () => {
      void chunk()
      void qc.prefetchQuery(opts)
    }
    return { onPointerEnter: go, onFocus: go }
  }
}

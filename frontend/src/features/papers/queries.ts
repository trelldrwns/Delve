import { useQuery } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import { usePrefetch } from '../../lib/prefetch'

// outside PaperPage.tsx so cards can prefetch without pulling the page into the main chunk
export const paperQuery = (id: string) => ({
  queryKey: ['paper', id],
  queryFn: () => must(api.GET('/api/papers/{paper_id}', { params: { path: { paper_id: id } } })),
})

export const usePaper = (id: string) => useQuery(paperQuery(id))

/** `{...prefetchPaper(id)}` on a link to /paper/:id */
export function usePrefetchPaper() {
  const prefetch = usePrefetch(() => import('./PaperPage'))
  return (id: string) => prefetch(paperQuery(id))
}

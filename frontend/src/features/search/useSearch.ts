import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api, must } from '../../api/client'
import type { components } from '../../api/schema'

export type SearchOut = components['schemas']['SearchOut']
export type Explain = components['schemas']['Explain']
export type Panel = 'all' | 'papers' | 'library' | 'people' | 'posts'
export type ResultPanel = Exclude<Panel, 'all'>

export const PREVIEW = 3 // the API returns 4 per panel in "all": a 4th means "See all" has more

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = window.setTimeout(() => setV(value), ms)
    return () => window.clearTimeout(t)
  }, [value, ms])
  return v
}

/** /api/search, debounced 150 ms; a newer query cancels the one in flight (via the signal). */
export function useSearch(query: string, panel: Panel) {
  const q = useDebounced(query.trim(), 150)
  const typing = query.trim() !== q
  const res = useQuery({
    queryKey: ['search', q, panel],
    queryFn: ({ signal }) =>
      must(api.GET('/api/search', { params: { query: { q, panel } }, signal })),
    enabled: q.length > 0,
    staleTime: 60_000,
    placeholderData: (prev, prevQuery) => (prevQuery?.queryKey[1] === q ? prev : undefined), // keep a panel switch from blanking
  })
  return { ...res, q, pending: typing || res.isFetching }
}

export function logClick(q: string, panel: ResultPanel, id: string, rank: number) {
  void api.POST('/api/search/click', { body: { q, panel, entity_id: id, rank } })
}

// ---------- recent searches (this device only) ----------

const RECENT_KEY = 'delve:recent-searches'

export function readRecent(): string[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]') as string[]
  } catch {
    return []
  }
}

export function pushRecent(q: string): void {
  const list = [q, ...readRecent().filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 8)
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify(list))
  } catch {
    /* storage blocked: recent searches are a convenience */
  }
}

export function clearRecent(): void {
  try {
    localStorage.removeItem(RECENT_KEY)
  } catch {
    /* ignore */
  }
}

// ---------- demo mode: "Why this result?" (dev builds, or once /?demo=1 has been opened) ----------

export function demoMode(): boolean {
  try {
    const p = new URLSearchParams(location.search).get('demo')
    if (p !== null) localStorage.setItem('delve:demo', p === '0' ? '0' : '1')
    return import.meta.env.DEV || localStorage.getItem('delve:demo') === '1'
  } catch {
    return import.meta.env.DEV
  }
}

import type { QueryClient } from '@tanstack/react-query'

type Obj = Record<string, unknown>

function deepPatch(data: unknown, match: (o: Obj) => boolean, patch: (o: Obj) => Obj): unknown {
  if (Array.isArray(data)) {
    let changed = false
    const out = data.map((x) => {
      const y = deepPatch(x, match, patch)
      if (y !== x) changed = true
      return y
    })
    return changed ? out : data
  }
  if (data && typeof data === 'object') {
    let o = data as Obj
    let changed = false
    const next: Obj = {}
    for (const [k, v] of Object.entries(o)) {
      const w = deepPatch(v, match, patch)
      if (w !== v) changed = true
      next[k] = w
    }
    if (changed) o = next
    return match(o) ? { ...o, ...patch(o) } : o
  }
  return data
}

/** Patch every cached copy of an entity (feeds, Commons, details, profiles) in one pass, so an
 * optimistic toggle shows everywhere at once and reverts everywhere on error. */
export function patchCached(qc: QueryClient, match: (o: Obj) => boolean, patch: (o: Obj) => Obj) {
  for (const q of qc.getQueryCache().getAll()) {
    const before = q.state.data
    const after = deepPatch(before, match, patch)
    if (after !== before) qc.setQueryData(q.queryKey, after)
  }
}

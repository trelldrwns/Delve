/** Relative time up to 7 days ("3h", "2d"), then a date ("12 Nov"), per DESIGN.md §10. */
export function relTime(iso: string, now = Date.now()): string {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000)
  if (s < 60) return 'now'
  if (s < 3600) return `${Math.floor(s / 60)}m`
  if (s < 86400) return `${Math.floor(s / 3600)}h`
  if (s < 7 * 86400) return `${Math.floor(s / 86400)}d`
  const d = new Date(iso)
  const sameYear = d.getFullYear() === new Date(now).getFullYear()
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    ...(sameYear ? {} : { year: 'numeric' }),
  })
}

/** Counts abbreviate above 999 ("1.2k"). */
export function compact(n: number): string {
  if (n < 1000) return String(n)
  if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0).replace(/\.0$/, '')}k`
  return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`
}

export const plural = (n: number, word: string) => `${compact(n)} ${word}${n === 1 ? '' : 's'}`

export const SOURCE_LABEL: Record<string, string> = {
  openalex: 'OpenAlex',
  arxiv: 'arXiv',
  semantic_scholar: 'S2',
  rss: 'RSS',
  user: 'Member-added',
}

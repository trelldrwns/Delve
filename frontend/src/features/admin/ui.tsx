import type { UseQueryResult } from '@tanstack/react-query'
import { ChevronRight } from 'lucide-react'
import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router'
import { ErrorState } from '../../components/EmptyState'
import { compact } from '../../lib/format'
import type { Drill } from './hooks'

export function PageHeader({
  title,
  sub,
  actions,
}: {
  title: string
  sub?: ReactNode
  actions?: ReactNode
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="type-display">{title}</h1>
        {sub && <p className="mt-1 type-meta text-muted">{sub}</p>}
      </div>
      {actions}
    </header>
  )
}

export function Card({
  title,
  sub,
  actions,
  children,
  className = '',
}: {
  title?: string
  sub?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section
      className={`min-w-0 rounded-2xl border border-hairline bg-surface p-4 md:p-5 ${className}`}
    >
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h2 className="type-body font-semibold">{title}</h2>}
            {sub && <p className="type-meta text-muted">{sub}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  )
}

export function KpiTile({
  label,
  value,
  previous,
}: {
  label: string
  value: number
  previous?: number
}) {
  const delta = previous ? (value - previous) / previous : null
  return (
    <div className="rounded-2xl border border-hairline bg-surface p-4">
      {/* two-line slot: a label that wraps ("Active members · 7d") keeps values in one row */}
      <p className="min-h-7 type-micro text-muted">{label}</p>
      <p className="mt-2 font-mono text-[28px] leading-8 tabular-nums">{compact(value)}</p>
      {delta !== null && (
        <p className="mt-1 type-meta tabular-nums text-muted">
          {delta >= 0 ? '+' : '−'}
          {Math.abs(delta * 100).toFixed(0)}% vs previous
        </p>
      )}
    </div>
  )
}

/** Loading skeleton, then an inline error with retry, then the content. */
export function Loaded<T>({
  q,
  children,
  height = 'h-64',
}: {
  q: UseQueryResult<T>
  children: (data: T) => ReactNode
  height?: string
}) {
  if (q.isError) return <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  if (q.data === undefined) return <div className={`skeleton rounded-2xl ${height}`} aria-busy />
  return (
    <div className={q.isFetching ? 'opacity-70 transition-opacity' : ''}>{children(q.data)}</div>
  )
}

export const drillHref = (d: Drill) => {
  const p = new URLSearchParams()
  for (const k of ['school', 'topic', 'member'] as const) if (d[k]) p.set(k, d[k])
  const s = p.toString()
  return `/admin${s ? `?${s}` : ''}`
}

export function Breadcrumbs({ crumbs }: { crumbs: (Drill & { label: string })[] }) {
  return (
    <nav aria-label="Drill-down" className="flex flex-wrap items-center gap-1 type-meta">
      {crumbs.map((c, i) => {
        const last = i === crumbs.length - 1
        return (
          <span key={i} className="flex items-center gap-1">
            {i > 0 && <ChevronRight size={14} className="text-faint" aria-hidden />}
            {last ? (
              <span aria-current="page" className="font-medium">
                {c.label}
              </span>
            ) : (
              <Link
                to={drillHref({
                  school: c.school ?? undefined,
                  topic: c.topic ?? undefined,
                  member: c.member ?? undefined,
                })}
                className="text-muted hover:text-text"
              >
                {c.label}
              </Link>
            )}
          </span>
        )
      })}
    </nav>
  )
}

/** Sequential heatmap fill: --surface-2 at zero, rising to --gold (DESIGN.md §2). */
/** Heat cell background plus a text colour that passes AA on it. In dark mode neither text
 *  colour reaches 4.5:1 on 73–87% gold, so cells jump from 72% straight to 88%. */
export function heat(v: number, max: number): CSSProperties {
  if (!v || !max) return { background: 'var(--surface-2)' }
  const pct = Math.round(12 + 88 * Math.sqrt(v / max))
  const strong = pct > 72
  return {
    background: `color-mix(in srgb, var(--gold) ${strong ? Math.max(pct, 88) : pct}%, var(--surface-2))`,
    color: strong ? 'var(--on-gold)' : 'var(--text)',
  }
}

export function Select<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
}) {
  return (
    <label className="flex items-center gap-2 type-meta text-muted">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className="h-9 rounded-xl border border-hairline bg-surface px-3 text-text"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )
}

export const num = (v: unknown): string =>
  typeof v === 'number'
    ? Number.isInteger(v)
      ? v.toLocaleString('en-IN')
      : v.toFixed(3)
    : v === null || v === undefined
      ? '–'
      : String(v)

export const shortDate = (iso: string) =>
  new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })

/** "26 Nov, 06:03": the same day-month style as shortDate, plus the time. */
export const stamp = (iso: string) =>
  `${shortDate(iso)}, ${new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })}`

/** Recharts theming: every colour is a token. */
export const chart = {
  grid: 'var(--hairline)',
  tick: { fill: 'var(--text-muted)', fontSize: 12 },
  focus: 'var(--gold)',
  ramp: ['var(--chart-2)', 'var(--chart-3)', 'var(--chart-4)', 'var(--chart-5)', 'var(--chart-1)'],
  tooltip: {
    contentStyle: {
      background: 'var(--surface)',
      border: '1px solid var(--hairline)',
      borderRadius: 12,
      fontSize: 13,
      color: 'var(--text)',
    },
    labelStyle: { color: 'var(--text-muted)' },
    cursor: { stroke: 'var(--hairline)' },
  },
} as const

import { useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { SegmentedControl } from '../../components/SegmentedControl'
import { compact } from '../../lib/format'
import { type Kind, type S, useCollaboration } from './hooks'
import { Card, Loaded, PageHeader, drillHref, heat } from './ui'

const KINDS = [
  { value: 'all', label: 'All' },
  { value: 'reply', label: 'Replies' },
  { value: 'upvote', label: 'Upvotes' },
  { value: 'follow', label: 'Follows' },
  { value: 'co_save', label: 'Co-saves' },
] as const

// "Arts, Humanities and Social Sciences" -> "Arts"; "Natural Sciences and Mathematics" -> "Natural Sciences"
const short = (name: string) => name.replace(/^School of /, '').split(/,| and /)[0]

export function CollaborationPage() {
  const [params, setParams] = useSearchParams()
  const kind = (params.get('kind') as Kind | null) ?? undefined
  const q = useCollaboration(kind)
  return (
    <>
      <PageHeader
        title="Collaboration"
        sub="Who interacts with whom, across schools"
        actions={
          <SegmentedControl
            label="Interaction"
            value={kind ?? 'all'}
            options={KINDS}
            onChange={(v) => setParams(v === 'all' ? {} : { kind: v }, { replace: true })}
          />
        }
      />
      <Loaded q={q} height="h-[420px]">
        {(d) => (
          <div className="grid gap-4 xl:grid-cols-2">
            <MatrixCard data={d} />
            <Card
              title="Community map"
              sub={`${d.communities} Louvain communities over ${d.nodes.length} members; the ${compact(d.edges.length)} strongest ties. Click a member to drill in.`}
            >
              <CommunityMap data={d} />
            </Card>
          </div>
        )}
      </Loaded>
    </>
  )
}

const VIEWS = [
  { value: 'count', label: 'Counts' },
  { value: 'row', label: 'Row %' },
] as const

function MatrixCard({ data }: { data: S['CollaborationOut'] }) {
  const [view, setView] = useState<'count' | 'row'>('count')
  return (
    <Card
      title="School × school"
      sub={`${Math.round(data.cross_share * 100)}% of interactions cross a school boundary. Rows act, columns receive.`}
      actions={
        <SegmentedControl label="Matrix values" value={view} options={VIEWS} onChange={setView} />
      }
    >
      <Matrix data={data} view={view} />
    </Card>
  )
}

function Matrix({ data, view }: { data: S['CollaborationOut']; view: 'count' | 'row' }) {
  // Row % divides each cell by its row total: the big diagonal no longer swamps the colour
  // scale, so which other schools a school reaches out to becomes visible
  const rows = data.matrix.map((r) => {
    const total = r.reduce((a, b) => a + b, 0) || 1
    return view === 'row' ? r.map((v) => (100 * v) / total) : r
  })
  const max = Math.max(1, ...rows.flat())
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <table className="border-separate border-spacing-1">
        <thead>
          <tr>
            <th>
              <span className="sr-only">From school</span>
            </th>
            {data.schools.map((s) => (
              <th key={s.id} scope="col" className="w-14 type-micro font-normal text-muted">
                {short(s.name)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.schools.map((s, i) => (
            <tr key={s.id}>
              <th scope="row" className="pr-2 text-right type-meta font-normal">
                <Link to={drillHref({ school: s.slug })} className="hover:underline">
                  {short(s.name)}
                </Link>
              </th>
              {rows[i].map((v, j) => {
                const raw = data.matrix[i][j]
                return (
                  <td
                    key={j}
                    title={`${short(s.name)} → ${short(data.schools[j].name)}: ${raw.toLocaleString('en-IN')}${view === 'row' ? ` (${v.toFixed(0)}% of the row)` : ''}`}
                    className={`h-12 min-w-14 rounded-lg px-1 text-center font-mono text-[12px] tabular-nums ${i === j ? 'outline outline-1 outline-hairline' : ''}`}
                    style={heat(v, max)}
                  >
                    {/* whole numbers throughout, no "1.4k" beside "600" */}
                    {view === 'row' ? `${v.toFixed(0)}%` : raw.toLocaleString('en-IN')}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const RAMP = [
  'var(--chart-1)',
  'var(--chart-2)',
  'var(--chart-3)',
  'var(--chart-4)',
  'var(--chart-5)',
]

function CommunityMap({ data }: { data: S['CollaborationOut'] }) {
  const navigate = useNavigate()
  const [hovered, setHovered] = useState<number | null>(null)
  const [pinned, setPinned] = useState<number | null>(null)
  const focus = hovered ?? pinned
  const setFocus = setHovered
  // legend: one chip per community with its size and most common school, so a community can
  // be picked out in gold instead of told apart by grey shade
  const legend = useMemo(() => {
    const by = new Map<number, { n: number; schools: Map<string, number> }>()
    for (const n of data.nodes) {
      if (n.community === null || n.community === undefined) continue
      const c = by.get(n.community) ?? { n: 0, schools: new Map() }
      c.n += 1
      if (n.school) c.schools.set(n.school, (c.schools.get(n.school) ?? 0) + 1)
      by.set(n.community, c)
    }
    return [...by]
      .map(([id, c]) => ({
        id,
        n: c.n,
        school: [...c.schools].sort((a, b) => b[1] - a[1])[0]?.[0],
      }))
      .sort((a, b) => b.n - a.n)
  }, [data])
  const { pos, maxW, maxPr } = useMemo(() => {
    const xs = data.nodes.map((n) => n.x)
    const ys = data.nodes.map((n) => n.y)
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    const pos = new Map(
      data.nodes.map((n) => [
        n.id,
        {
          x: 20 + ((n.x - x0) / (x1 - x0 || 1)) * 560,
          y: 20 + ((n.y - y0) / (y1 - y0 || 1)) * 380,
        },
      ]),
    )
    return {
      pos,
      maxW: Math.max(1, ...data.edges.map((e) => e.weight)),
      maxPr: Math.max(1, ...data.nodes.map((n) => n.pagerank ?? 0)),
    }
  }, [data])
  const comm = new Map(data.nodes.map((n) => [n.id, n.community]))
  // DOM order = Tab order: community by community, most central member first
  const byCommunity = [...data.nodes].sort(
    (a, b) => (a.community ?? -1) - (b.community ?? -1) || (b.pagerank ?? 0) - (a.pagerank ?? 0),
  )
  return (
    <div>
      <svg
        viewBox="0 0 600 420"
        className="h-auto w-full"
        role="group"
        aria-label="Member community map: Tab through members by community, Enter opens one"
      >
        <g>
          {data.edges.map((e) => {
            const a = pos.get(e.a)
            const b = pos.get(e.b)
            if (!a || !b) return null
            const on = focus !== null && comm.get(e.a) === focus && comm.get(e.b) === focus
            return (
              <line
                key={`${e.a}-${e.b}`}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={on ? 'var(--gold)' : 'var(--chart-4)'}
                strokeOpacity={on ? 0.6 : 0.08 + 0.3 * (e.weight / maxW)}
                strokeWidth={0.75}
              />
            )
          })}
        </g>
        {byCommunity.map((n) => {
          const p = pos.get(n.id)
          if (!p) return null
          const on = focus !== null && n.community === focus
          const open = () =>
            navigate(drillHref({ school: n.school_slug ?? undefined, member: n.handle }))
          return (
            <circle
              key={n.id}
              cx={p.x}
              cy={p.y}
              r={3 + 7 * Math.sqrt((n.pagerank ?? 0) / maxPr)}
              fill={on ? 'var(--gold)' : RAMP[(n.community ?? 0) % RAMP.length]}
              stroke="var(--surface)"
              strokeWidth={1}
              className="cursor-pointer"
              tabIndex={0}
              role="link"
              aria-label={`${n.name}, ${n.school ?? 'no school'}, community ${n.community}`}
              onMouseEnter={() => setFocus(n.community ?? null)}
              onMouseLeave={() => setFocus(null)}
              onFocus={() => setFocus(n.community ?? null)}
              onBlur={() => setFocus(null)}
              onClick={open}
              onKeyDown={(e) => {
                if (e.key === 'Enter') open()
              }}
            >
              <title>{`${n.name} (@${n.handle}) · ${n.school ?? 'no school'} · community ${n.community}`}</title>
            </circle>
          )
        })}
      </svg>
      <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Communities">
        {legend.map((c) => (
          <button
            key={c.id}
            type="button"
            aria-pressed={pinned === c.id}
            onClick={() => setPinned(pinned === c.id ? null : c.id)}
            onMouseEnter={() => setHovered(c.id)}
            onMouseLeave={() => setHovered(null)}
            className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 type-meta ${
              focus === c.id
                ? 'border-gold bg-gold-soft text-gold-text'
                : 'border-hairline text-muted'
            }`}
          >
            <span
              aria-hidden
              className="size-2.5 rounded-full"
              style={{ background: focus === c.id ? 'var(--gold)' : RAMP[c.id % RAMP.length] }}
            />
            {c.school ? short(c.school) : `Community ${c.id}`} · {c.n}
          </button>
        ))}
      </div>
      <p className="mt-2 type-meta text-muted">
        Node size is member PageRank. Pick a community (or hover a member) to light it up in gold;
        each chip names the community&apos;s most common school.
      </p>
    </div>
  )
}

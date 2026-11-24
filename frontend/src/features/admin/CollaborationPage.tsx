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
            <Card
              title="School × school"
              sub={`${Math.round(d.cross_share * 100)}% of interactions cross a school boundary. Rows act, columns receive.`}
            >
              <Matrix data={d} />
            </Card>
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

function Matrix({ data }: { data: S['CollaborationOut'] }) {
  const max = Math.max(1, ...data.matrix.flat())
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
              {data.matrix[i].map((v, j) => {
                return (
                  <td
                    key={j}
                    title={`${short(s.name)} → ${short(data.schools[j].name)}: ${v}`}
                    className={`h-12 min-w-12 rounded-lg text-center font-mono text-[12px] tabular-nums ${i === j ? 'outline outline-1 outline-hairline' : ''}`}
                    style={heat(v, max)}
                  >
                    {compact(v)}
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
  const [focus, setFocus] = useState<number | null>(null)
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
      <p className="mt-2 type-meta text-muted">
        Node size is member PageRank; shade is the community. Hover or focus a member to light up
        their community.
      </p>
    </div>
  )
}

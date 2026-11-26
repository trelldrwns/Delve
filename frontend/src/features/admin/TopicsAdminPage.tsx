import { Fragment, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { type S, useTopicsAdmin } from './hooks'
import { Card, Loaded, PageHeader, Select, chart, drillHref, heat, num, shortDate } from './ui'

export function TopicsAdminPage() {
  const [params, setParams] = useSearchParams()
  const school = params.get('school') ?? ''
  const q = useTopicsAdmin(school || undefined)
  return (
    <>
      <PageHeader
        title="Topics"
        sub="Distinct members active in each topic per week, and the hierarchical topic clusters"
        actions={
          q.data && (
            <Select
              label="School"
              value={school}
              options={[
                { value: '', label: 'All schools' },
                ...q.data.schools.map((s) => ({ value: s.slug, label: s.name })),
              ]}
              onChange={(v) => setParams(v ? { school: v } : {}, { replace: true })}
            />
          )
        }
      />
      <Loaded q={q} height="h-[480px]">
        {(d) => (
          <div className="grid gap-4">
            <Card
              title={`Topics × week${d.school ? ` · ${d.school.name}` : ''}`}
              sub="Grouped by coarse cluster. Click a cell to drill into that topic."
            >
              <Heatmap data={d} school={school || undefined} />
            </Card>
            <Card
              title="Topic clusters"
              sub={`Ward linkage on topic centroids (papers + posts). Coarse cut k=${d.clusters.k_l1} (silhouette ${num(d.clusters.silhouette_l1)}), fine cut k=${d.clusters.k_l2} (${num(d.clusters.silhouette_l2)}).`}
            >
              {d.dendrogram ? (
                <Dendrogram data={d} d={d.dendrogram} />
              ) : (
                <p className="type-meta text-muted">Not enough topics to cluster.</p>
              )}
            </Card>
            <Card
              title="Silhouette by number of clusters"
              sub="The coarse cut takes the best k in 2–8, the fine cut the best in 9–16 (gold)"
            >
              <Silhouette data={d.clusters} />
            </Card>
          </div>
        )}
      </Loaded>
    </>
  )
}

function Heatmap({ data, school }: { data: S['TopicsOut']; school?: string }) {
  const max = Math.max(1, ...data.rows.flatMap((r) => r.cells))
  const [hover, setHover] = useState<string | null>(null)
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      {/* w-full + flexible cells: the grid fills the card instead of its left 60% */}
      <table className="w-full min-w-[640px] border-separate border-spacing-[2px] text-left">
        <thead>
          <tr>
            <th className="sticky left-0 w-56 bg-surface">
              <span className="sr-only">Topic</span>
            </th>
            {data.weeks.map((w, i) => (
              <th key={w} className="relative h-5 type-micro font-normal text-muted" scope="col">
                {i % 4 === 0 ? (
                  <span className="absolute bottom-1 left-0 whitespace-nowrap normal-case">
                    {shortDate(w)}
                  </span>
                ) : (
                  <span className="sr-only">{shortDate(w)}</span>
                )}
              </th>
            ))}
            <th className="w-12 pl-2 type-micro text-muted">Total</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r, idx) => {
            const first = idx === 0 || r.cluster_l1 !== data.rows[idx - 1].cluster_l1
            return (
              <Fragment key={r.topic.id}>
                {first && (
                  // named cluster header instead of a bare number beside every row
                  <tr>
                    <th
                      colSpan={data.weeks.length + 2}
                      scope="colgroup"
                      className={`sticky left-0 bg-surface pb-1 type-micro font-medium text-muted ${idx ? 'pt-4' : 'pt-1'}`}
                    >
                      Cluster {r.cluster_l1 ?? '–'}
                      {r.cluster_l1_label && ` · ${r.cluster_l1_label}`}
                    </th>
                  </tr>
                )}
                <tr>
                  <th
                    scope="row"
                    title={r.topic.name}
                    className="sticky left-0 w-56 max-w-56 truncate bg-surface pr-3 type-meta font-normal"
                  >
                    <Link
                      to={drillHref({ school, topic: r.topic.slug })}
                      className="hover:underline"
                    >
                      {r.topic.name}
                    </Link>
                  </th>
                  {r.cells.map((v, i) => (
                    <td key={i} className="p-0">
                      <Link
                        to={drillHref({ school, topic: r.topic.slug })}
                        tabIndex={-1} // one tab stop per row: the topic name
                        aria-label={`${r.topic.name}, week of ${shortDate(data.weeks[i])}: ${v} members`}
                        title={`${r.topic.name} · ${shortDate(data.weeks[i])}: ${v} members`}
                        onMouseEnter={() => setHover(r.topic.id)}
                        onMouseLeave={() => setHover(null)}
                        className={`block h-4 min-w-4 rounded-[3px] ${hover === r.topic.id ? 'ring-1 ring-text/30' : ''}`}
                        style={heat(v, max)}
                      />
                    </td>
                  ))}
                  <td className="pl-2 font-mono text-[12px] tabular-nums text-muted">{r.total}</td>
                </tr>
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

const LEAF = 10 // scipy places leaves at x = 5, 15, 25, ...

function Dendrogram({ data, d }: { data: S['TopicsOut']; d: S['Dendrogram'] }) {
  const names = new Map(data.rows.map((r) => [r.topic.id, r]))
  const n = d.leaves.length
  const top = Math.max(...d.dcoord.flat()) * 1.05
  const W = Math.max(640, n * 22)
  const H = 260
  const LABEL = 150
  const x = (v: number) => (v / (n * LEAF)) * W
  const y = (v: number) => H - (v / top) * H
  const cut = (h: number | null | undefined, gold: boolean) =>
    h ? (
      <g>
        <line
          x1={0}
          x2={W}
          y1={y(h)}
          y2={y(h)}
          stroke={gold ? 'var(--gold)' : 'var(--text-faint)'}
          strokeDasharray="4 4"
        />
        <text
          x={W - 4}
          y={y(h) - 4}
          textAnchor="end"
          fontSize={11}
          fill={gold ? 'var(--gold-text)' : 'var(--text-muted)'}
        >
          {gold ? `k=${data.clusters.k_l1}` : `k=${data.clusters.k_l2}`}
        </text>
      </g>
    ) : null
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <svg width={W + 100} height={H + LABEL} role="img" aria-label={`Dendrogram of ${n} topics`}>
        {d.icoord.map((xs, i) => (
          <polyline
            key={i}
            points={xs.map((xv, j) => `${x(xv)},${y(d.dcoord[i][j])}`).join(' ')}
            fill="none"
            stroke="var(--chart-3)"
            strokeWidth={1.25}
          />
        ))}
        {cut(d.cut_l2, false)}
        {cut(d.cut_l1, true)}
        {d.leaves.map((id, i) => {
          const r = names.get(id)
          return (
            <text
              key={id}
              transform={`translate(${x(i * LEAF + 5)},${H + 8}) rotate(55)`}
              fontSize={11}
              fill="var(--text-muted)"
            >
              <title>
                {r
                  ? `${r.topic.name}: cluster ${r.cluster_l1_label}, silhouette ${num(r.silhouette)}`
                  : ''}
              </title>
              {r?.topic.name ?? id}
            </text>
          )
        })}
      </svg>
    </div>
  )
}

function Silhouette({ data }: { data: S['ClusterStats'] }) {
  const rows = Object.entries(data.scores).map(([k, v]) => ({ k: Number(k), v }))
  return (
    <div className="h-48">
      <ResponsiveContainer>
        <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -12 }}>
          <XAxis dataKey="k" tick={chart.tick} stroke={chart.grid} />
          <YAxis
            tick={chart.tick}
            stroke={chart.grid}
            domain={[0, 'auto']}
            tickFormatter={(v: number) => v.toFixed(2)}
          />
          <Tooltip
            {...chart.tooltip}
            cursor={{ fill: 'var(--surface-2)' }}
            formatter={(v) => num(Number(v))}
            labelFormatter={(k) => `k = ${k}`}
          />
          <Bar dataKey="v" name="Silhouette" radius={[3, 3, 0, 0]} isAnimationActive={false}>
            {rows.map((r) => (
              <Cell
                key={r.k}
                fill={r.k === data.k_l1 || r.k === data.k_l2 ? 'var(--gold)' : 'var(--chart-4)'}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

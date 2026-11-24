import { Link } from 'react-router'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { SOURCE_LABEL, compact } from '../../lib/format'
import { type S, useLibraryAdmin } from './hooks'
import { Card, Loaded, PageHeader, chart, shortDate } from './ui'

export function LibraryAdminPage() {
  const q = useLibraryAdmin()
  return (
    <>
      <PageHeader
        title="Library"
        sub={q.data && `${q.data.papers.toLocaleString('en-IN')} canonical papers`}
      />
      <Loaded q={q} height="h-[420px]">
        {(d) => (
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Most saved">
              <PaperList
                papers={d.most_saved}
                metric={(p) => `${p.saves} saves · ${p.savers} members`}
              />
            </Card>
            <Card title="Most discussed" sub="Posts sharing the paper, plus their replies">
              <PaperList
                papers={d.most_discussed}
                metric={(p) => `${p.posts} posts · ${p.comments} replies`}
              />
            </Card>
            <Card
              title="Source mix"
              sub="Papers per source; a deduplicated paper counts once per source"
            >
              <div className="h-56">
                <ResponsiveContainer>
                  <BarChart
                    data={d.sources.map((s) => ({
                      ...s,
                      label: SOURCE_LABEL[s.source] ?? s.source,
                    }))}
                    layout="vertical"
                    margin={{ left: 24, right: 16 }}
                  >
                    <CartesianGrid stroke={chart.grid} horizontal={false} />
                    <XAxis type="number" tick={chart.tick} stroke={chart.grid} />
                    <YAxis
                      type="category"
                      dataKey="label"
                      tick={chart.tick}
                      stroke={chart.grid}
                      width={96}
                    />
                    <Tooltip {...chart.tooltip} cursor={{ fill: 'var(--surface-2)' }} />
                    <Bar
                      dataKey="papers"
                      name="Papers"
                      fill="var(--chart-3)"
                      radius={[0, 3, 3, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card
              title="Ingestion growth"
              sub="Canonical papers in the library, by the day they arrived"
            >
              <div className="h-56">
                <ResponsiveContainer>
                  <AreaChart data={d.growth} margin={{ top: 8, right: 8, left: -8 }}>
                    <CartesianGrid stroke={chart.grid} vertical={false} />
                    <XAxis
                      dataKey="day"
                      tickFormatter={shortDate}
                      tick={chart.tick}
                      stroke={chart.grid}
                      minTickGap={24}
                    />
                    <YAxis tick={chart.tick} stroke={chart.grid} tickFormatter={compact} />
                    <Tooltip {...chart.tooltip} labelFormatter={(l) => shortDate(String(l))} />
                    <Area
                      type="stepAfter"
                      dataKey="total"
                      name="Papers"
                      stroke={chart.focus}
                      fill="var(--gold-soft)"
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        )}
      </Loaded>
    </>
  )
}

function PaperList({
  papers,
  metric,
}: {
  papers: S['PaperStat'][]
  metric: (p: S['PaperStat']) => string
}) {
  if (!papers.length) return <p className="py-8 text-center type-meta text-muted">Nothing yet.</p>
  return (
    <ol className="divide-y divide-hairline">
      {papers.map((p, i) => (
        <li key={p.id} className="flex gap-3 py-2.5">
          <span className="w-5 shrink-0 pt-0.5 font-mono text-[12px] tabular-nums text-faint">
            {i + 1}
          </span>
          <div className="min-w-0">
            <Link to={`/paper/${p.id}`} className="line-clamp-2 type-paper-title hover:underline">
              {p.title}
            </Link>
            <p className="type-meta text-muted">
              {[p.year, p.topic].filter(Boolean).join(' · ')}
              <span className="ml-2 tabular-nums text-text">{metric(p)}</span>
            </p>
          </div>
        </li>
      ))}
    </ol>
  )
}

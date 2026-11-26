import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { compact } from '../../lib/format'
import { type Drill, useDrilldown, useOverview } from './hooks'
import {
  Breadcrumbs,
  Card,
  KpiTile,
  Loaded,
  PageHeader,
  chart,
  drillHref,
  shortDate,
  stamp,
} from './ui'

// small multiples: one chart per measure, so searches (~130 a week) no longer flatten
// questions (~5) on a shared axis, and no chart needs six grey shades told apart
const SERIES = [
  { key: 'active', label: 'Active members', focus: true },
  { key: 'posts', label: 'Posts' },
  { key: 'comments', label: 'Comments' },
  { key: 'saves', label: 'Saves' },
  { key: 'searches', label: 'Searches' },
  { key: 'questions', label: 'Questions' },
] as const

type Weekly = { week: string } & Record<(typeof SERIES)[number]['key'], number>

function Small({ data, series }: { data: Weekly[]; series: (typeof SERIES)[number] }) {
  const last = data.at(-1)?.[series.key]
  return (
    <figure className="min-w-0">
      <figcaption className="flex items-baseline justify-between gap-2">
        <span className="type-meta font-medium">{series.label}</span>
        {last !== undefined && (
          <span className="font-mono text-[12px] tabular-nums text-muted">
            {compact(last)} last week
          </span>
        )}
      </figcaption>
      <div className="mt-1 h-28">
        <ResponsiveContainer>
          <LineChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: -24 }}>
            <CartesianGrid stroke={chart.grid} vertical={false} />
            <XAxis
              dataKey="week"
              tickFormatter={shortDate}
              tick={chart.tick}
              stroke={chart.grid}
              minTickGap={32}
            />
            <YAxis tick={chart.tick} stroke={chart.grid} tickCount={3} allowDecimals={false} />
            <Tooltip {...chart.tooltip} labelFormatter={(l) => `Week of ${shortDate(String(l))}`} />
            <Line
              dataKey={series.key}
              name={series.label}
              stroke={'focus' in series ? chart.focus : 'var(--chart-2)'}
              dot={false}
              strokeWidth={'focus' in series ? 2.5 : 1.5}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}

export function OverviewPage() {
  const q = useOverview()
  return (
    <>
      <PageHeader
        title="Overview"
        sub={
          q.data &&
          `As of ${shortDate(q.data.as_of)} (newest activity) · warehouse built ${q.data.built_at ? stamp(q.data.built_at) : '–'}`
        }
      />
      <Loaded q={q} height="h-28">
        {(d) => (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
            {d.kpis.map((k) => (
              <KpiTile key={k.key} label={k.label} value={k.value} previous={k.previous} />
            ))}
          </div>
        )}
      </Loaded>
      <Card
        title="Engagement over time"
        sub="Per week, each measure on its own scale; active members in gold"
        className="mt-4"
      >
        <Loaded q={q}>
          {(d) => (
            <div className="grid gap-x-6 gap-y-5 sm:grid-cols-2 xl:grid-cols-3">
              {SERIES.map((s) => (
                <Small key={s.key} data={d.weekly} series={s} />
              ))}
            </div>
          )}
        </Loaded>
      </Card>
      <DrillDown />
    </>
  )
}

/** University → school → topic → member; the level lives in the URL (?school=&topic=&member=). */
function DrillDown() {
  const [params] = useSearchParams()
  const query: Drill = {
    school: params.get('school') ?? undefined,
    topic: params.get('topic') ?? undefined,
    member: params.get('member') ?? undefined,
  }
  const q = useDrilldown(query)
  const ref = useRef<HTMLDivElement>(null)
  const deep = params.toString()
  useEffect(() => {
    // arriving from a heatmap cell, matrix row or map node: bring the drill-down into view
    if (deep) ref.current?.scrollIntoView({ block: 'start' })
  }, [deep])
  return (
    <div ref={ref} className="scroll-mt-4">
      <Card
        title="Drill-down"
        sub="University → school → topic → member. Click a bar to go one level deeper."
        className="mt-4"
      >
        <Loaded q={q}>
          {(d) => {
            const max = Math.max(1, ...d.children.map((c) => c.events))
            const childHref = (key: string) =>
              d.child_level === 'school'
                ? drillHref({ school: key })
                : d.child_level === 'topic'
                  ? drillHref({ ...query, topic: key })
                  : d.child_level === 'member'
                    ? drillHref({ ...query, member: key })
                    : null
            return (
              <>
                {d.crumbs.length > 1 && (
                  <Breadcrumbs
                    crumbs={d.crumbs.map((c) => ({
                      label: c.label,
                      school: c.school ?? undefined,
                      topic: c.topic ?? undefined,
                      member: c.member ?? undefined,
                    }))}
                  />
                )}
                <div className="mt-3 flex flex-wrap items-baseline gap-x-6 gap-y-1">
                  <h3 className="type-title">{d.title}</h3>
                  <p className="type-meta tabular-nums text-muted">
                    {compact(d.events)} events · {compact(d.members)} members
                  </p>
                  {d.level === 'member' && query.member && (
                    <Link
                      to={`/u/${query.member}`}
                      className="type-meta text-gold-text hover:underline"
                    >
                      Open profile
                    </Link>
                  )}
                </div>
                <div className="mt-4 grid gap-6 lg:grid-cols-[1fr_1.1fr]">
                  <div className="h-56">
                    <ResponsiveContainer>
                      <BarChart data={d.weekly} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
                        <CartesianGrid stroke={chart.grid} vertical={false} />
                        <XAxis
                          dataKey="week"
                          tickFormatter={shortDate}
                          tick={chart.tick}
                          stroke={chart.grid}
                          minTickGap={24}
                        />
                        <YAxis tick={chart.tick} stroke={chart.grid} />
                        <Tooltip
                          {...chart.tooltip}
                          cursor={{ fill: 'var(--surface-2)' }}
                          labelFormatter={(l) => `Week of ${shortDate(String(l))}`}
                        />
                        <Bar
                          dataKey="events"
                          name="Events"
                          fill={chart.focus}
                          radius={[3, 3, 0, 0]}
                          isAnimationActive={false}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <ul className="max-h-80 overflow-y-auto pr-1">
                    {d.children.map((c) => {
                      const href = childHref(c.key)
                      const body = (
                        <>
                          <div className="flex items-baseline justify-between gap-3">
                            <span className="truncate type-meta font-medium">
                              {c.label}
                              {c.sub && (
                                <span className="ml-2 font-normal text-muted">{c.sub}</span>
                              )}
                            </span>
                            <span className="shrink-0 font-mono text-[12px] tabular-nums text-muted">
                              {compact(c.events)}
                              {d.child_level !== 'member' &&
                                d.level !== 'member' &&
                                ` · ${c.members}m`}
                            </span>
                          </div>
                          <div className="mt-1 h-1.5 rounded-full bg-surface-2">
                            <div
                              className="h-full rounded-full bg-[var(--chart-3)]"
                              style={{ width: `${(100 * c.events) / max}%` }}
                            />
                          </div>
                        </>
                      )
                      return (
                        <li key={c.key}>
                          {href ? (
                            <Link
                              to={href}
                              className="block rounded-lg px-2 py-2 hover:bg-surface-2"
                            >
                              {body}
                            </Link>
                          ) : (
                            <div className="px-2 py-2">{body}</div>
                          )}
                        </li>
                      )
                    })}
                    {!d.children.length && (
                      <li className="py-8 text-center type-meta text-muted">No activity here.</li>
                    )}
                  </ul>
                </div>
              </>
            )
          }}
        </Loaded>
      </Card>
    </div>
  )
}

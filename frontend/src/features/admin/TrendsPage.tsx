import { Flame } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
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
import { Button } from '../../components/Field'
import { SegmentedControl } from '../../components/SegmentedControl'
import { useToast } from '../../components/Toast'
import { type AlertMethod, type S, useAlerts, useReviewAlert, useTrendsAdmin } from './hooks'
import { Card, Loaded, PageHeader, chart, num, shortDate } from './ui'

export function TrendsPage() {
  const q = useTrendsAdmin()
  return (
    <>
      <PageHeader
        title="Trends & alerts"
        sub="Distinct members per topic-day (IST), rebuilt nightly"
      />
      <div className="grid gap-4">
        <Card
          title="Trending now"
          sub={
            q.data?.as_of
              ? `As of ${shortDate(q.data.as_of)} (newest activity). Decayed 7-day activity over the 28-day baseline; last 60 days`
              : 'Decayed 7-day activity over the 28-day baseline; last 60 days'
          }
        >
          <Loaded q={q} height="h-40">
            {(d) =>
              d.trending.length ? (
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  {d.trending.map((t) => (
                    <Spark key={t.topic.id} t={t} days={d.days} />
                  ))}
                </div>
              ) : (
                <>
                  <p className="type-meta text-muted">
                    No topic reaches {d.threshold.toFixed(1)}× its baseline
                    {d.as_of ? ` on ${shortDate(d.as_of)}` : ''}.
                    {d.rising.length > 0 && ' Closest to trending:'}
                  </p>
                  {d.rising.length > 0 && (
                    <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                      {d.rising.map((t) => (
                        <Spark key={t.topic.id} t={t} days={d.days} muted />
                      ))}
                    </div>
                  )}
                </>
              )
            }
          </Loaded>
        </Card>
        <Alerts />
        <Card
          title="Count-Min Sketch vs exact counts"
          sub="Topic-day stream from `make eval EVAL=spikes`; error in members, memory in bytes"
        >
          <Loaded q={q} height="h-40">
            {(d) => <Sketches rows={d.sketches} />}
          </Loaded>
        </Card>
      </div>
    </>
  )
}

function Spark({
  t,
  days,
  muted = false,
}: {
  t: S['TrendTopic']
  days: string[]
  muted?: boolean
}) {
  const data = days.map((d, i) => ({ d, v: t.series[i] }))
  return (
    <Link
      to={`/topic/${t.topic.slug}`}
      className="rounded-xl border border-hairline p-3 hover:bg-surface-2"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate type-meta font-medium">{t.topic.name}</span>
        <span
          className={`flex shrink-0 items-center gap-1 font-mono text-[12px] ${muted ? 'text-muted' : 'text-gold-text'}`}
        >
          {!muted && <Flame size={14} aria-hidden />} {t.score.toFixed(2)}×
        </span>
      </div>
      <div className="mt-2 h-14">
        <ResponsiveContainer>
          <LineChart data={data}>
            <YAxis hide domain={[0, 'auto']} />
            <Line
              dataKey="v"
              stroke={muted ? 'var(--chart-3)' : chart.focus}
              dot={false}
              strokeWidth={1.5}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Link>
  )
}

function Alerts() {
  const [method, setMethod] = useState<AlertMethod>('zscore')
  const [show, setShow] = useState<'open' | 'all'>('open')
  const q = useAlerts(method)
  const review = useReviewAlert()
  const toast = useToast()
  return (
    <Card
      title="Spike alerts"
      sub="Each alert is one topic-day above its baseline. Acknowledge real spikes; dismiss false alarms."
      actions={
        <div className="flex flex-wrap gap-2">
          <SegmentedControl
            label="Detector"
            value={method}
            options={[
              { value: 'zscore', label: 'z-score' },
              { value: 'ewma', label: 'EWMA' },
            ]}
            onChange={setMethod}
          />
          <SegmentedControl
            label="Show"
            value={show}
            options={[
              { value: 'open', label: 'Open' },
              { value: 'all', label: 'All' },
            ]}
            onChange={setShow}
          />
        </div>
      }
    >
      <Loaded q={q}>
        {(alerts) => {
          const weeks = new Map<string, number>()
          for (const a of alerts) {
            const d = new Date(a.day)
            d.setDate(d.getDate() - ((d.getDay() + 6) % 7)) // Monday of its week
            const k = d.toISOString().slice(0, 10)
            weeks.set(k, (weeks.get(k) ?? 0) + 1)
          }
          // every week from the first alert to the last, empty ones too: an even axis, no gaps
          const keys = [...weeks.keys()].sort()
          const timeline: { week: string; n: number }[] = []
          if (keys.length) {
            const end = new Date(keys[keys.length - 1])
            for (let d = new Date(keys[0]); d <= end; d.setUTCDate(d.getUTCDate() + 7)) {
              const k = d.toISOString().slice(0, 10)
              timeline.push({ week: k, n: weeks.get(k) ?? 0 })
            }
          }
          const list = alerts.filter((a) => show === 'all' || a.status === 'open')
          return (
            <>
              <div className="h-40">
                <ResponsiveContainer>
                  <BarChart data={timeline} margin={{ top: 4, right: 4, left: -24 }}>
                    <CartesianGrid stroke={chart.grid} vertical={false} />
                    <XAxis
                      dataKey="week"
                      tickFormatter={shortDate}
                      tick={chart.tick}
                      stroke={chart.grid}
                      minTickGap={24}
                    />
                    <YAxis allowDecimals={false} tick={chart.tick} stroke={chart.grid} />
                    <Tooltip
                      {...chart.tooltip}
                      cursor={{ fill: 'var(--surface-2)' }}
                      labelFormatter={(l) => `Week of ${shortDate(String(l))}`}
                    />
                    <Bar
                      dataKey="n"
                      name="Alerts"
                      fill={chart.focus}
                      radius={[3, 3, 0, 0]}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-4 max-h-[420px] divide-y divide-hairline overflow-y-auto">
                {list.map((a) => (
                  <li
                    key={a.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-2.5"
                  >
                    <div className="min-w-0">
                      <Link
                        to={`/topic/${a.topic.slug}`}
                        className="type-meta font-medium hover:underline"
                      >
                        {a.topic.name}
                      </Link>
                      <p className="type-meta tabular-nums text-muted">
                        {shortDate(a.day)} · {a.count} members vs{' '}
                        {a.baseline_mean?.toFixed(1) ?? '–'} usual · z {a.z?.toFixed(1) ?? '–'}
                        {a.status !== 'open' && <span className="ml-2 type-micro">{a.status}</span>}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      {(a.status === 'open'
                        ? (['acknowledged', 'dismissed'] as const)
                        : (['open'] as const)
                      ).map((status) => (
                        <Button
                          key={status}
                          variant={status === 'dismissed' ? 'ghost' : 'secondary'}
                          className="!h-9 !px-3 type-meta"
                          disabled={review.isPending}
                          onClick={() =>
                            review.mutate(
                              { id: a.id, status },
                              { onError: (e) => toast(e.message) },
                            )
                          }
                        >
                          {status === 'acknowledged'
                            ? 'Acknowledge'
                            : status === 'dismissed'
                              ? 'Dismiss'
                              : 'Reopen'}
                        </Button>
                      ))}
                    </div>
                  </li>
                ))}
                {!list.length && (
                  <li className="py-8 text-center type-meta text-muted">No open alerts.</li>
                )}
              </ul>
            </>
          )
        }}
      </Loaded>
    </Card>
  )
}

const SKETCH_COLS = [
  ['sketch', 'Sketch'],
  ['mean_abs_error', 'Mean abs. error'],
  ['top1pct_rel_error', 'Top-1% rel. error'],
  ['within_eps_N', 'Within εN'],
  ['bytes', 'Bytes'],
  ['exact_bytes', 'Exact bytes'],
] as const

function Sketches({ rows }: { rows: Record<string, unknown>[] }) {
  if (!rows.length)
    return <p className="type-meta text-muted">Run `make eval EVAL=spikes` to fill this panel.</p>
  return (
    <div className="overflow-x-auto" tabIndex={0}>
      <table className="w-full text-left type-meta">
        <thead>
          <tr className="text-muted">
            {SKETCH_COLS.map(([k, label]) => (
              <th key={k} className="py-1.5 pr-4 font-medium">
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-hairline font-mono text-[12px] tabular-nums">
          {rows.map((r, i) => (
            <tr key={i}>
              {SKETCH_COLS.map(([k]) => (
                <td
                  key={k}
                  className={`py-1.5 pr-4 ${k === 'sketch' ? 'font-sans text-[13px]' : ''}`}
                >
                  {num(r[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

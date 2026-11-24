import { compact, relTime } from '../../lib/format'
import { usePipeline } from './hooks'
import { Card, Loaded, PageHeader, num } from './ui'

const COUNTS = ['fetched', 'new', 'updated', 'unchanged', 'failed'] as const

export function PipelinePage() {
  const q = usePipeline()
  return (
    <>
      <PageHeader
        title="Pipeline health"
        sub="Ingestion runs, nightly jobs, the warehouse build and the assistant"
      />
      <Loaded q={q} height="h-[420px]">
        {(d) => {
          const wh = d.warehouse as {
            exported_at?: string
            silver_read?: string
            gold_rows?: Record<string, number>
            clusters?: { k_l1?: number; silhouette_l1?: number }
          }
          return (
            <div className="grid gap-4">
              <div className="grid gap-4 lg:grid-cols-2">
                <Card
                  title="Warehouse"
                  sub={
                    wh.exported_at
                      ? `Built ${wh.exported_at.replace('T', ' ')} · silver read via ${wh.silver_read}`
                      : 'Not built yet: run make jobs JOBS=warehouse'
                  }
                >
                  <dl className="grid grid-cols-2 gap-x-6 gap-y-1 type-meta sm:grid-cols-3">
                    {Object.entries(wh.gold_rows ?? {}).map(([t, n]) => (
                      <div
                        key={t}
                        className="flex justify-between gap-2 border-b border-hairline py-1"
                      >
                        <dt className="truncate font-mono text-[12px] text-muted">{t}</dt>
                        <dd className="font-mono text-[12px] tabular-nums">{compact(n)}</dd>
                      </div>
                    ))}
                  </dl>
                </Card>
                <Card
                  title="Research assistant"
                  sub="Members’ questions (evaluation runs excluded)"
                >
                  <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {[
                      ['Questions', compact(d.rag.questions)],
                      ['Abstained', `${Math.round(d.rag.abstained * 100)}%`],
                      ['From cache', `${Math.round(d.rag.cached * 100)}%`],
                      ['p50 latency', d.rag.p50_ms ? `${(d.rag.p50_ms / 1000).toFixed(1)} s` : '–'],
                      ['p95 latency', d.rag.p95_ms ? `${(d.rag.p95_ms / 1000).toFixed(1)} s` : '–'],
                    ].map(([k, v]) => (
                      <div key={k}>
                        <dt className="type-micro text-muted">{k}</dt>
                        <dd className="font-mono text-[20px] tabular-nums">{v}</dd>
                      </div>
                    ))}
                  </dl>
                  <p className="mt-3 type-meta text-muted">
                    {Object.entries(d.rag.by_provider)
                      .map(([p, n]) => `${p} ${n}`)
                      .join(' · ') || 'No questions yet'}
                  </p>
                </Card>
              </div>
              <Card
                title="Runs"
                sub="Newest first; ingestion sources and job:<name> rows from make jobs"
              >
                <div className="overflow-x-auto" tabIndex={0}>
                  <table className="w-full text-left type-meta">
                    <thead className="text-muted">
                      <tr>
                        {['Source', 'Mode', 'Status', 'Started', 'Duration', ...COUNTS].map((h) => (
                          <th key={h} className="py-1.5 pr-4 font-medium capitalize">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline">
                      {d.runs.map((r) => (
                        <tr key={r.id} title={r.error ?? undefined}>
                          <td className="py-1.5 pr-4 font-mono text-[12px]">{r.source}</td>
                          <td className="pr-4">{r.mode}</td>
                          <td
                            className={`pr-4 ${r.status === 'failed' ? 'text-danger' : r.status === 'ok' ? 'text-success' : 'text-muted'}`}
                          >
                            {r.status}
                          </td>
                          <td className="pr-4 whitespace-nowrap text-muted">
                            {relTime(r.started_at)}
                          </td>
                          <td className="pr-4 font-mono text-[12px] tabular-nums">
                            {r.seconds === null ? '–' : `${r.seconds.toFixed(1)} s`}
                          </td>
                          {COUNTS.map((c) => (
                            <td key={c} className="pr-4 font-mono text-[12px] tabular-nums">
                              {num(r[c])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          )
        }}
      </Loaded>
    </>
  )
}

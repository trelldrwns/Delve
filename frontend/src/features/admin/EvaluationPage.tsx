import { useEvaluation } from './hooks'
import { Card, Loaded, PageHeader, num } from './ui'

const TITLES: Record<string, string> = {
  search: 'Search',
  dedup: 'De-duplication',
  authors: 'Author linking',
  graph: 'Graphs (PageRank)',
  recs: 'Recommendations',
  spikes: 'Spike detection',
  sketches: 'Stream sketches',
  spam: 'Spam detection',
  rag: 'Research assistant (RAG)',
  topics: 'Topic clustering',
}

/** Every headline table from eval/results/summary.json, for the viva. */
export function EvaluationPage() {
  const q = useEvaluation()
  return (
    <>
      <PageHeader title="Evaluation" sub="Regenerate every number with make eval" />
      <Loaded q={q} height="h-[420px]">
        {(components) =>
          components.length ? (
            <div className="grid gap-4">
              {components.map((c) => {
                const m = c.meta as {
                  git_sha?: string
                  corpus_hash?: string
                  seed?: number
                  timestamp?: string
                }
                const cols = c.table.length ? Object.keys(c.table[0]) : []
                return (
                  <Card
                    key={c.name}
                    title={TITLES[c.name] ?? c.name}
                    sub={
                      <span className="font-mono text-[12px]">
                        git {m.git_sha} · corpus {m.corpus_hash?.slice(0, 12)} · seed {m.seed} ·{' '}
                        {m.timestamp?.replace('T', ' ')}
                      </span>
                    }
                  >
                    <div className="overflow-x-auto" tabIndex={0}>
                      <table className="w-full text-left type-meta">
                        <thead className="text-muted">
                          <tr>
                            {cols.map((k) => (
                              <th key={k} className="py-1.5 pr-4 font-medium whitespace-nowrap">
                                {k}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-hairline">
                          {c.table.map((r, i) => (
                            <tr key={i}>
                              {cols.map((k, j) => (
                                <td
                                  key={k}
                                  className={`py-1.5 pr-4 ${j === 0 || typeof r[k] !== 'number' ? '' : 'font-mono text-[12px] tabular-nums'}`}
                                >
                                  {num(r[k])}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )
              })}
            </div>
          ) : (
            <p className="py-16 text-center type-body text-muted">No results yet. Run make eval.</p>
          )
        }
      </Loaded>
    </>
  )
}

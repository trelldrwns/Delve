import { useState } from 'react'
import { Link } from 'react-router'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Field'
import { Tabs } from '../../components/Tabs'
import { useToast } from '../../components/Toast'
import { relTime } from '../../lib/format'
import { type FlagStatus, type S, useFlags, useReviewFlags } from './hooks'
import { Card, Loaded, PageHeader, num } from './ui'

const MODEL_LABEL: Record<string, string> = {
  iforest: 'Isolation Forest',
  rules: 'Rules',
}

type Group = { key: string; member: S['FlagOut']['member']; flags: S['FlagOut'][]; top: number }

/** One card per member: the account flags (Isolation Forest, rules) and any flagged posts. */
function group(flags: S['FlagOut'][]): Group[] {
  const by = new Map<string, Group>()
  for (const f of flags) {
    const key = f.member?.id ?? f.entity_id
    const g = by.get(key) ?? { key, member: f.member, flags: [], top: 0 }
    g.flags.push(f)
    g.top = Math.max(g.top, f.score)
    by.set(key, g)
  }
  return [...by.values()].sort((a, b) => b.top - a.top)
}

export function ModerationPage() {
  const [status, setStatus] = useState<FlagStatus>('open')
  const q = useFlags(status)
  return (
    <>
      <PageHeader title="Moderation" sub="Flagged members and content, highest score first" />
      <Tabs
        label="Flag status"
        value={status}
        tabs={[
          { value: 'open', label: 'Open' },
          { value: 'confirmed', label: 'Confirmed' },
          { value: 'dismissed', label: 'Dismissed' },
        ]}
        onChange={setStatus}
      />
      <div className="mt-4">
        <Loaded q={q}>
          {(flags) => {
            const groups = group(flags)
            if (!groups.length)
              return <p className="py-16 text-center type-body text-muted">The queue is empty.</p>
            return (
              <div className="grid gap-3 lg:grid-cols-2">
                {groups.map((g) => (
                  <FlagCard key={g.key} g={g} open={status === 'open'} />
                ))}
              </div>
            )
          }}
        </Loaded>
      </div>
    </>
  )
}

function FlagCard({ g, open }: { g: Group; open: boolean }) {
  const review = useReviewFlags()
  const toast = useToast()
  const act = (action: 'confirm' | 'dismiss') =>
    review.mutate(
      { ids: g.flags.map((f) => f.id), action },
      {
        onSuccess: () =>
          toast(
            action === 'confirm' ? 'Confirmed: their posts and replies are hidden' : 'Dismissed',
          ),
        onError: (e) => toast(e.message),
      },
    )
  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        {g.member ? (
          <Link to={`/u/${g.member.handle}`} className="flex min-w-0 items-center gap-3">
            <Avatar name={g.member.name} url={g.member.avatar_url} />
            <div className="min-w-0">
              <p className="truncate type-body font-medium">{g.member.name}</p>
              <p className="truncate type-meta text-muted">
                @{g.member.handle} · {g.member.role}
                {g.member.school && ` · ${g.member.school}`}
              </p>
            </div>
          </Link>
        ) : (
          <p className="type-meta text-muted">Unknown member</p>
        )}
        {/* the highest of the scores below, labelled so it doesn't read as a second score */}
        <span className="shrink-0 text-right">
          <span className="block type-micro text-muted">Top score</span>
          <span className="font-mono text-[13px] tabular-nums">{num(g.top)}</span>
        </span>
      </div>
      <ul className="mt-3 space-y-3">
        {g.flags.map((f) => (
          <li key={f.id} className="rounded-xl bg-surface-2 p-3">
            <p className="type-micro text-muted">
              {MODEL_LABEL[f.model] ?? f.model} · {f.entity_type} · score {num(f.score)} ·{' '}
              {relTime(f.created_at)}
            </p>
            {f.snippet && <p className="mt-1 line-clamp-2 type-meta">“{f.snippet}”</p>}
            <ul className="mt-1 list-disc pl-5 type-meta text-muted">
              {f.reasons.map((r, i) => (
                <li key={i}>{String((r as { label?: unknown }).label ?? JSON.stringify(r))}</li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {open && (
        <div className="mt-4 flex gap-2">
          <Button
            variant="secondary"
            className="!h-10"
            loading={review.isPending}
            onClick={() => act('confirm')}
          >
            Confirm spam
          </Button>
          <Button
            variant="ghost"
            className="!h-10"
            disabled={review.isPending}
            onClick={() => act('dismiss')}
          >
            Dismiss
          </Button>
        </div>
      )}
    </Card>
  )
}

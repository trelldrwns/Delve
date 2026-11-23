import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowBigUp, AtSign, CheckCircle2, MessageCircle, Sparkles, UserPlus } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, must } from '../../api/client'
import type { NotificationOut } from '../../api/types'
import { Avatar } from '../../components/Avatar'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { nextCursor } from '../../components/InfiniteList'
import { relTime } from '../../lib/format'

/** Unread count for the header bell, polled every 30 s. */
export function useUnread() {
  return useQuery({
    queryKey: ['unread'],
    queryFn: () => must(api.GET('/api/notifications/unread-count')),
    refetchInterval: 30_000,
    staleTime: 10_000,
  })
}

const VERB: Record<string, string> = {
  reply: 'replied to your post',
  reply_comment: 'replied to you',
  upvote_post: 'upvoted your post',
  upvote_comment: 'upvoted your reply',
  follow: 'followed you',
  answer: 'marked your reply as the answer',
  trend: 'is trending',
}
const ICON = {
  reply: MessageCircle,
  reply_comment: AtSign,
  upvote_post: ArrowBigUp,
  upvote_comment: ArrowBigUp,
  follow: UserPlus,
  answer: CheckCircle2,
  trend: Sparkles,
} as const

function group(n: NotificationOut, now: number) {
  const age = now - new Date(n.created_at).getTime()
  const startOfToday = new Date(now).setHours(0, 0, 0, 0)
  if (new Date(n.created_at).getTime() >= startOfToday) return 'Today'
  if (age < 7 * 86400_000) return 'This week'
  return 'Earlier'
}

export function NotificationsPage() {
  const qc = useQueryClient()
  const [now] = useState(Date.now)
  const q = useInfiniteQuery({
    queryKey: ['notifications'],
    queryFn: ({ pageParam }) =>
      must(api.GET('/api/notifications', { params: { query: { cursor: pageParam } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
    refetchInterval: 30_000,
  })
  const markAll = useMutation({
    mutationFn: () => must(api.POST('/api/notifications/read', { body: {} })),
    onSuccess: (r) => qc.setQueryData(['unread'], r),
  })
  const unread = q.data?.pages.some((p) => p.items.some((n) => !n.read))
  const { mutate } = markAll
  // opening the page marks everything read; unread rows keep their dot until the next visit
  useEffect(() => {
    if (unread) mutate()
  }, [unread, mutate])

  let body
  if (q.isPending) body = <Skeletons kind="person" />
  else if (q.isError) body = <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
  else {
    const items = q.data.pages.flatMap((p) => p.items)
    if (!items.length) body = <EmptyState>You’re all caught up.</EmptyState>
    else {
      const groups = new Map<string, NotificationOut[]>()
      for (const n of items) groups.set(group(n, now), [...(groups.get(group(n, now)) ?? []), n])
      body = (
        <>
          {[...groups].map(([label, ns]) => (
            <section key={label} className="pt-4">
              <h2 className="pb-1 type-micro text-muted">{label}</h2>
              {ns.map((n) => (
                <Row key={n.id} n={n} />
              ))}
            </section>
          ))}
          {q.hasNextPage && (
            <button
              type="button"
              onClick={() => q.fetchNextPage()}
              className="h-12 w-full type-meta text-muted"
            >
              {q.isFetchingNextPage ? 'Loading…' : 'Show older'}
            </button>
          )}
        </>
      )
    }
  }
  return (
    <>
      <h1 className="pb-1 pt-4 type-title">Notifications</h1>
      {body}
    </>
  )
}

function Row({ n }: { n: NotificationOut }) {
  const Icon = ICON[n.type as keyof typeof ICON] ?? MessageCircle
  const who = n.actor?.name ?? 'Someone'
  const content = (
    <div className="flex gap-3 py-3">
      <div className="relative">
        <Avatar name={who} url={n.actor?.avatar_url} />
        <span className="absolute -bottom-1 -right-1 grid size-5 place-items-center rounded-full bg-surface text-gold-text">
          <Icon size={12} strokeWidth={2} aria-hidden />
        </span>
      </div>
      <div className="min-w-0 flex-1">
        <p className="type-body">
          {n.type === 'trend' ? (
            <>
              <b className="font-semibold">{n.snippet}</b> {VERB.trend}
            </>
          ) : (
            <>
              <b className="font-semibold">{who}</b> {VERB[n.type] ?? n.type}
            </>
          )}
          <span className="text-muted"> · {relTime(n.created_at)}</span>
        </p>
        {n.snippet && n.type !== 'trend' && (
          <p className="truncate type-meta text-muted">{n.snippet}</p>
        )}
      </div>
      {!n.read && (
        <span className="mt-2 size-2 shrink-0 rounded-full bg-gold" aria-label="Unread" />
      )}
    </div>
  )
  return n.link ? <Link to={n.link}>{content}</Link> : content
}

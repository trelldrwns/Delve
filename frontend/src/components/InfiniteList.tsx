import type { InfiniteData, UseInfiniteQueryResult } from '@tanstack/react-query'
import { motion, useReducedMotion } from 'motion/react'
import { useEffect, useRef, type ReactNode } from 'react'
import { dur, ease } from '../design/motion'
import { EmptyState, ErrorState, Skeletons } from './EmptyState'

type PageT<T> = { items: T[]; next_cursor?: string | null }

/** A cursor-paged list with skeleton, empty and error states, a first-paint stagger
 * (30 ms apart, max 8 rows) and auto-loading at the bottom. */
export function InfiniteList<T>({
  query,
  render,
  rowKey,
  empty,
  skeleton = 'post',
}: {
  query: UseInfiniteQueryResult<InfiniteData<PageT<T>>>
  render: (item: T) => ReactNode
  rowKey: (item: T) => string
  empty: ReactNode
  skeleton?: 'post' | 'paper' | 'person'
}) {
  const sentinel = useRef<HTMLDivElement>(null)
  const reduced = useReducedMotion()
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = query
  useEffect(() => {
    const el = sentinel.current
    if (!el || !hasNextPage) return
    const io = new IntersectionObserver(
      ([e]) => e.isIntersecting && !isFetchingNextPage && fetchNextPage(),
      { rootMargin: '600px' },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [hasNextPage, isFetchingNextPage, fetchNextPage])

  if (query.isPending) return <Skeletons kind={skeleton} />
  if (query.isError)
    return <ErrorState message={query.error.message} onRetry={() => query.refetch()} />
  const items = query.data.pages.flatMap((p) => p.items)
  if (!items.length) return <>{empty}</>
  const firstPage = query.data.pages[0]?.items.length ?? 0
  return (
    <div>
      {items.map((item, i) => (
        <motion.div
          key={rowKey(item)}
          initial={i < Math.min(firstPage, 8) && !reduced ? { opacity: 0, y: 8 } : false}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: dur.base, ease: ease.out, delay: i * 0.03 }}
        >
          {render(item)}
        </motion.div>
      ))}
      <div ref={sentinel} />
      {isFetchingNextPage && <Skeletons n={2} kind={skeleton} />}
      {!hasNextPage && items.length > 8 && <EmptyState>You’re all caught up.</EmptyState>}
    </div>
  )
}

/** next_cursor -> TanStack's getNextPageParam. */
export const nextCursor = <P extends { next_cursor?: string | null }>(p: P) =>
  p.next_cursor ?? undefined

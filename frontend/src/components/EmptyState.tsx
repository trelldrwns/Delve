import type { ReactNode } from 'react'
import { Button } from './Field'

/** One line of muted copy and at most one gold action (DESIGN.md §7). */
export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="py-16 text-center">
      <p className="type-body text-muted">{children}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/** Inline error with a retry (DESIGN.md §7). */
export function ErrorState({ message, onRetry }: { message?: string; onRetry: () => void }) {
  return (
    <div className="py-12 text-center" role="alert">
      <p className="type-body text-muted">{message || 'Couldn’t load this.'}</p>
      <Button variant="secondary" className="mt-4" onClick={onRetry}>
        Try again
      </Button>
    </div>
  )
}

/** Skeleton shaped like a Threads-style post row. */
export function PostSkeleton() {
  return (
    <div className="flex gap-3 border-b border-hairline py-4" aria-hidden>
      <div className="skeleton size-9 shrink-0 rounded-full" />
      <div className="flex-1 space-y-2 pt-1">
        <div className="skeleton h-3 w-1/3" />
        <div className="skeleton h-3.5 w-full" />
        <div className="skeleton h-3.5 w-4/5" />
      </div>
    </div>
  )
}

/** Skeleton shaped like a full PaperCard. */
export function PaperSkeleton() {
  return (
    <div className="space-y-2 border-b border-hairline py-4" aria-hidden>
      <div className="skeleton h-4 w-11/12" />
      <div className="skeleton h-4 w-2/3" />
      <div className="skeleton h-3 w-1/2" />
      <div className="flex gap-2 pt-1">
        <div className="skeleton h-4 w-14" />
        <div className="skeleton h-4 w-10" />
      </div>
    </div>
  )
}

export function PersonSkeleton() {
  return (
    <div className="flex items-center gap-3 py-3" aria-hidden>
      <div className="skeleton size-9 shrink-0 rounded-full" />
      <div className="flex-1 space-y-2">
        <div className="skeleton h-3 w-1/3" />
        <div className="skeleton h-3 w-1/2" />
      </div>
    </div>
  )
}

export function Skeletons({
  n = 6,
  kind = 'post',
}: {
  n?: number
  kind?: 'post' | 'paper' | 'person'
}) {
  const S = kind === 'paper' ? PaperSkeleton : kind === 'person' ? PersonSkeleton : PostSkeleton
  return (
    <div aria-busy>
      {Array.from({ length: n }, (_, i) => (
        <S key={i} />
      ))}
    </div>
  )
}

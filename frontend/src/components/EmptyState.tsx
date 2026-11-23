import type { ReactNode } from 'react'

/** One line of muted copy and at most one gold action (DESIGN.md §7). */
export function EmptyState({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="py-16 text-center">
      <p className="type-body text-muted">{children}</p>
      {action && <div className="mt-4">{action}</div>}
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

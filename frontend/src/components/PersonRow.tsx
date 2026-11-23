import { motion } from 'motion/react'
import { useState } from 'react'
import { Link } from 'react-router'
import type { PersonOut } from '../api/types'
import { useFollow } from '../features/people/useFollow'
import { Avatar, RoleBadge } from './Avatar'

export function FollowButton({
  kind,
  id,
  following,
  label,
}: {
  kind: 'user' | 'topic'
  id: string
  following: boolean
  label: string
}) {
  const follow = useFollow(kind)
  // optimistic: flip now, fall back to the server answer (or the old value on error)
  const [optimistic, setOptimistic] = useState<boolean | null>(null)
  const on = optimistic ?? following
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.97 }}
      aria-pressed={on}
      aria-label={`${on ? 'Unfollow' : 'Follow'} ${label}`}
      onClick={() => {
        setOptimistic(!on)
        follow.mutate({ key: id, follow: !on }, { onSettled: () => setOptimistic(null) })
      }}
      className={`h-9 shrink-0 rounded-xl px-4 type-meta font-semibold ${
        on ? 'border border-hairline text-muted' : 'bg-text text-bg'
      }`}
    >
      {on ? 'Following' : 'Follow'}
    </motion.button>
  )
}

/** Avatar, name, school, shared-interest reason, Follow (DESIGN.md §8). */
export function PersonRow({
  person,
  showFollow = true,
}: {
  person: PersonOut
  showFollow?: boolean
}) {
  const u = person.user
  return (
    <div className="flex items-center gap-3 py-3">
      <Link to={`/u/${u.handle}`} className="flex min-w-0 flex-1 items-center gap-3">
        <Avatar name={u.name} url={u.avatar_url} />
        <div className="min-w-0">
          <p className="flex items-center gap-1.5 truncate type-body font-medium">
            {u.name} <RoleBadge role={u.role} />
          </p>
          <p className="truncate type-meta text-muted">
            {[u.school?.replace(/^School of /, ''), person.reason].filter(Boolean).join(' · ')}
          </p>
        </div>
      </Link>
      {showFollow && (
        <FollowButton kind="user" id={u.handle} following={person.is_following} label={u.name} />
      )}
    </div>
  )
}

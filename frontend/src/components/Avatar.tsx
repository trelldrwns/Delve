import { initials } from './Header'

const SIZES = { sm: 'size-6 text-[10px]', md: 'size-9 text-[13px]', lg: 'size-16 text-[22px]' }

/** Initials on --surface-2 (DESIGN.md §11 default); an uploaded avatar if there is one. */
export function Avatar({
  name,
  url,
  size = 'md',
}: {
  name: string
  url?: string | null
  size?: keyof typeof SIZES
}) {
  if (url)
    return <img src={url} alt="" className={`${SIZES[size]} shrink-0 rounded-full object-cover`} />
  return (
    <span
      aria-hidden
      className={`${SIZES[size]} grid shrink-0 place-items-center rounded-full bg-surface-2 font-medium text-muted`}
    >
      {initials(name)}
    </span>
  )
}

export function RoleBadge({ role }: { role: string }) {
  if (role === 'student') return null
  return <span className="rounded-md bg-surface-2 px-1.5 py-0.5 type-micro text-muted">{role}</span>
}

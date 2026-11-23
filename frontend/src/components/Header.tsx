import { Bell } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useMe } from '../features/auth/useAuth'

export function Wordmark({ size = 'text-[22px]' }: { size?: string }) {
  return (
    <span className={`font-serif italic leading-none tracking-tight ${size}`}>
      delve<span className="text-gold not-italic">·</span>
    </span>
  )
}

/** Sticky blurred header: wordmark left, bell + avatar right. Hairline shows once scrolled. */
export function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0]?.toUpperCase())
    .slice(0, 2)
    .join('')
}

export function Header() {
  const { data: me } = useMe()
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <header
      className={`glass sticky top-0 z-30 border-b pt-[env(safe-area-inset-top)] transition-colors ${
        scrolled ? 'border-hairline' : 'border-transparent'
      }`}
    >
      <div className="mx-auto flex h-14 max-w-[680px] items-center justify-between px-4 md:px-6 lg:px-8">
        <Link to="/" aria-label="Delve home">
          <Wordmark />
        </Link>
        <div className="flex items-center gap-1">
          <Link
            to="/notifications"
            aria-label="Notifications"
            className="grid size-11 place-items-center rounded-full text-muted"
          >
            <Bell size={20} strokeWidth={1.75} />
          </Link>
          {/* phase 4: links to the profile; settings move into its menu */}
          <Link
            to="/settings"
            aria-label="Profile and settings"
            className="grid size-11 place-items-center rounded-full"
          >
            <span className="grid size-8 place-items-center rounded-full bg-surface-2 type-meta font-medium text-muted">
              {initials(me?.name ?? '')}
            </span>
          </Link>
        </div>
      </div>
    </header>
  )
}

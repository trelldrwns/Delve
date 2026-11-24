import { motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { Outlet, useLocation, useMatch, useNavigationType } from 'react-router'
import { Dock } from '../components/Dock'
import { Header } from '../components/Header'
import { dur, ease } from '../design/motion'
import { ComposeProvider } from '../features/posts/Compose'
import { useOnline } from '../lib/pwa'

export function AppShell() {
  const [searchOpen, setSearchOpen] = useState(false)
  const onPost = useMatch('/post/:id') // the pinned reply composer replaces the dock here
  const location = useLocation()
  const online = useOnline()
  const navType = useNavigationType()
  const reduced = useReducedMotion()
  const [firstKey] = useState(location.key) // no transition on the first page of a visit
  // Opening a result pushes a new history entry, so search closes behind it; Back returns to
  // the entry search pushed when it opened (`delveSearch`), and search reopens there.
  const [seenKey, setSeenKey] = useState(location.key)
  if (seenKey !== location.key) {
    setSeenKey(location.key)
    setSearchOpen(Boolean(window.history.state?.delveSearch))
  }
  return (
    <ComposeProvider>
      <motion.div
        // the current page dims and scales back while search is open (DESIGN.md §6.2 step 5)
        animate={searchOpen ? { scale: 0.98, opacity: 0.5 } : { scale: 1, opacity: 1 }}
        transition={{ duration: dur.base, ease: ease.out }}
        style={{ transformOrigin: '50% 0%' }}
        aria-hidden={searchOpen || undefined}
        inert={searchOpen || undefined}
      >
        <Header />
        <main className="mx-auto max-w-[680px] px-4 pb-32 md:px-6 lg:px-8">
          {!online && (
            <p
              role="status"
              className="mt-2 rounded-xl border border-hairline px-3 py-2 type-meta text-muted"
            >
              You’re offline. Showing what’s already loaded; changes will fail until you reconnect.
            </p>
          )}
          {/* push navigation (DESIGN.md §5): the new page slides 24 px in from the right, or
              from the left on Back; keyed by path, so tab and filter changes don't move it */}
          <motion.div
            key={location.pathname}
            initial={
              location.key === firstKey ? false : { opacity: 0, x: navType === 'POP' ? -24 : 24 }
            }
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: reduced ? 0.12 : dur.slow, ease: ease.out }}
          >
            <Outlet />
          </motion.div>
        </main>
      </motion.div>
      {!onPost && <Dock open={searchOpen} onOpenChange={setSearchOpen} />}
    </ComposeProvider>
  )
}

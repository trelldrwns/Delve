import { motion } from 'motion/react'
import { useState } from 'react'
import { Outlet, useMatch } from 'react-router'
import { Dock } from '../components/Dock'
import { Header } from '../components/Header'
import { dur, ease } from '../design/motion'
import { ComposeProvider } from '../features/posts/Compose'

export function AppShell() {
  const [searchOpen, setSearchOpen] = useState(false)
  const onPost = useMatch('/post/:id') // the pinned reply composer replaces the dock here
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
          <Outlet />
        </main>
      </motion.div>
      {!onPost && <Dock open={searchOpen} onOpenChange={setSearchOpen} />}
    </ComposeProvider>
  )
}

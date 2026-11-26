import {
  House,
  LibraryBig,
  MessagesSquare,
  Plus,
  Search,
  Sparkles,
  X,
  type LucideIcon,
} from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion, type PanInfo } from 'motion/react'
import { useCallback, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { NavLink } from 'react-router'
import { dur, ease, spring } from '../design/motion'
import { useMediaQuery } from '../lib/useMediaQuery'
import { SearchSurface, type SearchMode } from './SearchSurface'
import { SegmentedControl } from './SegmentedControl'
import { useCompose } from '../features/posts/Compose'

type Item =
  | { kind: 'link'; key: string; to: string; label: string; icon: LucideIcon; end?: boolean }
  | { kind: 'compose'; key: string; label: string; icon: LucideIcon }
  | { kind: 'sep'; key: string }

// left to right; exits stagger from the search end outward (DESIGN.md §6.2 step 3)
const ITEMS: Item[] = [
  { kind: 'link', key: 'home', to: '/', label: 'Home', icon: House, end: true },
  { kind: 'link', key: 'commons', to: '/commons', label: 'Commons', icon: MessagesSquare },
  { kind: 'link', key: 'library', to: '/library', label: 'Library', icon: LibraryBig },
  { kind: 'compose', key: 'compose', label: 'Compose', icon: Plus },
  { kind: 'sep', key: 'sep' },
]

const MODES = [
  { value: 'search', label: 'Search', icon: Search },
  { value: 'ask', label: 'Ask', accent: true, icon: Sparkles },
] as const

const KEEP_QUERY_MS = 60_000
// outlives the dock (it unmounts on post pages), so Back from a result restores the query
const kept = { query: '', mode: 'search' as SearchMode, asked: null as string | null, closedAt: 0 }

type Props = { open: boolean; onOpenChange: (open: boolean) => void }

/** The floating dock. Its search button morphs the whole dock into the search bar (DESIGN.md §6). */
export function Dock({ open, onOpenChange }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const hideRef = useRef<HTMLDivElement>(null)
  const trapRef = useRef<HTMLDivElement>(null)
  const [query, setQuery] = useState(kept.query)
  const [mode, setMode] = useState<SearchMode>(kept.mode)
  const [asked, setAsked] = useState<string | null>(kept.asked)
  const desktop = useMediaQuery('(min-width: 1024px)')
  const reduced = useReducedMotion()
  const morph = reduced ? { duration: 0 } : spring.snappy

  const openSearch = useCallback(() => {
    // Must run synchronously inside the tap handler: this is what makes iOS open the keyboard.
    inputRef.current?.focus({ preventScroll: true })
    if (open) return
    if (Date.now() - kept.closedAt > KEEP_QUERY_MS) {
      setQuery('')
      setAsked(null)
    }
    hideRef.current?.classList.remove('dock-hidden')
    history.pushState({ ...history.state, delveSearch: true }, '')
    onOpenChange(true)
  }, [open, onOpenChange])

  const closeSearch = useCallback(() => {
    if (history.state?.delveSearch)
      history.back() // the popstate listener closes
    else onOpenChange(false)
  }, [onOpenChange])

  // while open: back button closes, body scroll locked; on close: dismiss keyboard
  useEffect(() => {
    if (!open) return
    const input = inputRef.current
    const root = document.documentElement
    root.style.overflow = 'hidden'
    const onPop = () => onOpenChange(false)
    window.addEventListener('popstate', onPop)
    return () => {
      window.removeEventListener('popstate', onPop)
      root.style.overflow = ''
      input?.blur()
      kept.closedAt = Date.now()
    }
  }, [open, onOpenChange])

  useEffect(() => {
    Object.assign(kept, { query, mode, asked })
  }, [query, mode, asked])

  // keyboard avoidance: CSS vars from visualViewport, written straight to the DOM (no re-render)
  useEffect(() => {
    const vv = window.visualViewport
    if (!open || !vv) return
    const root = document.documentElement
    const update = () => {
      const kb = Math.max(0, root.clientHeight - (vv.height + vv.offsetTop))
      root.style.setProperty('--kb', `${kb}px`)
      root.style.setProperty('--vv-top', `${vv.offsetTop}px`)
      root.style.setProperty('--vv-h', `${vv.height}px`)
    }
    update()
    vv.addEventListener('resize', update)
    vv.addEventListener('scroll', update)
    return () => {
      vv.removeEventListener('resize', update)
      vv.removeEventListener('scroll', update)
      for (const v of ['--kb', '--vv-top', '--vv-h']) root.style.removeProperty(v)
    }
  }, [open])

  // shortcuts: "/" and Cmd/Ctrl+K open; Esc closes; Cmd/Ctrl+Enter switches to Ask
  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (open) {
        if (e.key === 'Escape') {
          e.preventDefault()
          closeSearch()
        } else if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
          e.preventDefault()
          setMode('ask')
          setAsked(inputRef.current?.value.trim() || null)
        }
        return
      }
      const t = e.target as HTMLElement | null
      const typing = !!t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))
      if ((e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) || (e.key === '/' && !typing)) {
        e.preventDefault()
        openSearch()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, openSearch, closeSearch])

  // hide on scroll down, return on scroll up or at the top; never while search is open
  useEffect(() => {
    if (open) return
    let last = window.scrollY
    const onScroll = () => {
      const y = window.scrollY
      const el = hideRef.current
      if (el && (y <= 0 || y < last - 4)) el.classList.remove('dock-hidden')
      else if (el && y > last + 4 && y > 56) el.classList.add('dock-hidden')
      last = y
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [open])

  const onSwipeDown = (_: PointerEvent, info: PanInfo) => {
    if (info.offset.y > 48 || info.velocity.y > 500) closeSearch()
  }

  const trapFocus = (e: KeyboardEvent<HTMLDivElement>) => {
    if (!open || e.key !== 'Tab' || !trapRef.current) return
    const els = [
      ...trapRef.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([tabindex="-1"])',
      ),
    ]
    const first = els[0]
    const last = els[els.length - 1]
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault()
      last?.focus()
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault()
      first?.focus()
    }
  }

  const pick = (text: string, m: SearchMode) => {
    setMode(m)
    setQuery(text)
    setAsked(m === 'ask' ? text : null)
    inputRef.current?.focus()
  }

  return (
    <div
      ref={trapRef}
      onKeyDown={trapFocus}
      role={open ? 'dialog' : undefined}
      aria-modal={open || undefined}
      aria-label={open ? 'Search Delve' : undefined}
    >
      <AnimatePresence>
        {open && (
          <SearchSurface
            key="surface"
            query={query}
            mode={mode}
            asked={asked}
            desktop={desktop}
            onClose={closeSearch}
            onPick={pick}
            onSwipeDown={onSwipeDown}
          />
        )}
      </AnimatePresence>

      {/* content fades out before it reaches the floating dock instead of running under it */}
      {!(open && desktop) && (
        <div
          aria-hidden
          className="pointer-events-none fixed inset-x-0 bottom-0 z-50 h-[calc(env(safe-area-inset-bottom)+96px)] bg-linear-to-t from-bg via-bg/85 to-transparent"
        />
      )}

      <div
        className={`kb-ride pointer-events-none fixed inset-x-0 z-50 flex justify-center px-3 ${
          open && desktop ? 'top-[12vh]' : 'bottom-[calc(env(safe-area-inset-bottom)+12px)]'
        }`}
      >
        <div ref={hideRef} className="dock-hide flex w-full justify-center">
          <motion.nav
            layout
            transition={morph}
            aria-label="Primary"
            onPanEnd={open ? onSwipeDown : undefined}
            className="glass pointer-events-auto relative flex h-14 items-center gap-1 px-2 shadow-dock"
            style={{
              borderRadius: 28,
              width: open ? '100%' : undefined,
              maxWidth: open ? 720 : undefined,
              touchAction: open ? 'pan-x' : undefined,
            }}
          >
            <AnimatePresence mode="popLayout" initial={false}>
              {!open &&
                ITEMS.map((item, i) => (
                  <motion.div
                    key={item.key}
                    initial={{ opacity: 0, scale: 0.85 }}
                    animate={{ opacity: 1, scale: 1, transition: { ...morph, delay: i * 0.02 } }}
                    exit={{
                      opacity: 0,
                      scale: 0.85,
                      transition: {
                        duration: dur.fast,
                        ease: ease.in,
                        delay: (ITEMS.length - 1 - i) * 0.02,
                      },
                    }}
                    className="flex items-center"
                  >
                    <DockItem item={item} />
                  </motion.div>
                ))}
            </AnimatePresence>

            <motion.div
              layout
              transition={morph}
              className={`relative flex h-10 items-center bg-surface-2 ${
                open ? 'min-w-0 flex-1 gap-2 pl-3 pr-1' : 'w-10 justify-center'
              }`}
              style={{ borderRadius: 20 }}
            >
              {!open && (
                <button
                  type="button"
                  aria-label="Search"
                  title="Search ( / )"
                  onClick={openSearch}
                  className="absolute inset-0 z-10 rounded-full"
                />
              )}
              <motion.span layout="position" transition={morph} className="text-muted" aria-hidden>
                <Search size={20} strokeWidth={1.75} />
              </motion.span>
              {/* Always in the DOM and focusable (never display:none) so focus() can open the keyboard */}
              <input
                ref={inputRef}
                type="text"
                inputMode="search"
                enterKeyHint={mode === 'ask' ? 'send' : 'search'}
                autoComplete="off"
                autoCorrect="off"
                spellCheck={false}
                tabIndex={open ? 0 : -1}
                aria-label={mode === 'ask' ? 'Ask a research question' : 'Search Delve'}
                placeholder={
                  mode === 'ask' ? 'Ask a research question…' : 'Search papers, people, posts'
                }
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value)
                  setAsked(null)
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && mode === 'ask' && query.trim()) setAsked(query.trim())
                }}
                className={`bg-transparent p-0 text-[16px] text-text outline-none placeholder:text-muted ${
                  open ? 'min-w-0 flex-1' : 'pointer-events-none w-0 opacity-0'
                }`}
              />
              {open && (
                <button
                  type="button"
                  aria-label={query ? 'Clear search' : 'Close search'}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    if (!query) return closeSearch()
                    setQuery('')
                    setAsked(null)
                  }}
                  className="grid size-9 shrink-0 place-items-center rounded-full text-muted"
                >
                  <X size={18} strokeWidth={1.75} />
                </button>
              )}
            </motion.div>

            {/* popLayout: the exiting toggle leaves the flow at once, so the dock measures its true closed width */}
            <AnimatePresence mode="popLayout" initial={false}>
              {open && (
                <motion.div
                  key="mode"
                  layout="position"
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1, transition: { ...morph, delay: 0.06 } }}
                  exit={{ opacity: 0, transition: { duration: dur.instant } }}
                >
                  <SegmentedControl
                    label="Search mode"
                    value={mode}
                    options={MODES}
                    // phones: icons only, so the query field keeps the width (it was cut to ~20 chars)
                    iconOnly={!desktop}
                    onChange={(m) => {
                      setMode(m)
                      setAsked(null)
                    }}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </motion.nav>
        </div>
      </div>
    </div>
  )
}

function DockItem({ item }: { item: Item }) {
  const compose = useCompose()
  if (item.kind === 'sep') return <span className="mx-1 h-6 w-px bg-hairline" aria-hidden />
  const Icon = item.icon
  const cls = 'relative grid size-11 place-items-center rounded-full'
  if (item.kind === 'compose') {
    return (
      <motion.button
        type="button"
        aria-label={item.label}
        title={item.label}
        whileTap={{ scale: 0.97 }}
        onClick={() => compose()}
        className={`${cls} text-muted`}
      >
        <motion.span whileTap={{ scale: 0.92 }}>
          <Icon size={22} strokeWidth={1.75} />
        </motion.span>
      </motion.button>
    )
  }
  return (
    <NavLink to={item.to} end={item.end} aria-label={item.label} title={item.label} className={cls}>
      {({ isActive }) => (
        <>
          <motion.span whileTap={{ scale: 0.92 }} className={isActive ? 'text-text' : 'text-muted'}>
            <Icon size={22} strokeWidth={isActive ? 2.25 : 1.75} />
          </motion.span>
          {isActive && (
            <motion.span
              layoutId="dock-dot"
              transition={spring.snappy}
              className="absolute bottom-1 size-1 rounded-full bg-gold"
            />
          )}
        </>
      )}
    </NavLink>
  )
}

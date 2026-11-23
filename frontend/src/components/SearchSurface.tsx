import { AnimatePresence, motion, useReducedMotion, type PanInfo } from 'motion/react'
import { Sparkles } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { dur, ease } from '../design/motion'
import {
  fakeSearch,
  recentSearches,
  trendingTopics,
  tryAsking,
  type Paper,
  type Results,
} from '../features/search/fakeData'

export type SearchMode = 'search' | 'ask'
type Panel = 'all' | 'papers' | 'library' | 'people' | 'posts'

const PANELS: { id: Panel; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'papers', label: 'Papers' },
  { id: 'library', label: 'Library' },
  { id: 'people', label: 'People' },
  { id: 'posts', label: 'Posts' },
]

type Props = {
  query: string
  mode: SearchMode
  asked: string | null
  desktop: boolean
  onClose: () => void
  onPick: (text: string, mode: SearchMode) => void
  onSwipeDown: (e: PointerEvent, info: PanInfo) => void
}

/** Debounced (150 ms) fake search with a simulated network delay. Phase 5 swaps in /api/search. */
function useFakeSearch(query: string) {
  const q = query.trim()
  const [done, setDone] = useState<{ q: string; results: Results } | null>(null)
  useEffect(() => {
    if (!q) return
    const t = window.setTimeout(() => setDone({ q, results: fakeSearch(q) }), 150 + 250)
    return () => window.clearTimeout(t)
  }, [q])
  const results = q && done?.q === q ? done.results : null
  return { loading: !!q && !results, results }
}

export function SearchSurface({
  query,
  mode,
  asked,
  desktop,
  onClose,
  onPick,
  onSwipeDown,
}: Props) {
  const reduced = useReducedMotion()
  const { loading, results } = useFakeSearch(mode === 'search' ? query : '')
  const [panel, setPanel] = useState<Panel>('all')
  const [recent, setRecent] = useState(recentSearches)
  const total = results
    ? results.papers.length + results.library.length + results.people.length + results.posts.length
    : 0

  let body: ReactNode
  if (mode === 'ask') {
    body = asked ? (
      <div className="py-4">
        <p className="type-title">{asked}</p>
        <p className="mt-3 type-body text-muted">
          Ask Delve answers from library passages with citations. It arrives in phase 8.
        </p>
      </div>
    ) : (
      <Section label="Try asking">
        <SuggestionList items={tryAsking} onPick={(t) => onPick(t, 'ask')} />
      </Section>
    )
  } else if (!query.trim()) {
    body = (
      <>
        {recent.length > 0 && (
          <Section
            label="Recent"
            action={
              <button type="button" className="type-meta text-muted" onClick={() => setRecent([])}>
                Clear
              </button>
            }
          >
            <div className="flex flex-wrap gap-2">
              {recent.map((r) => (
                <Chip key={r} onClick={() => onPick(r, 'search')}>
                  {r}
                </Chip>
              ))}
            </div>
          </Section>
        )}
        <Section label="Trending">
          <div className="flex flex-wrap gap-2">
            {trendingTopics.map((t) => (
              <Chip key={t.name} onClick={() => onPick(t.name, 'search')}>
                {t.spiking && <Sparkles size={14} className="text-gold" aria-label="Spiking" />}
                {t.name}
              </Chip>
            ))}
          </div>
        </Section>
        <Section label="Try asking">
          <SuggestionList items={tryAsking} onPick={(t) => onPick(t, 'ask')} />
        </Section>
      </>
    )
  } else {
    body = (
      <>
        <div
          className={`sticky top-0 z-10 -mx-4 flex gap-2 overflow-x-auto px-4 py-3 ${desktop ? 'bg-surface' : 'bg-bg'}`}
        >
          {PANELS.map((p) => (
            <Chip key={p.id} selected={panel === p.id} onClick={() => setPanel(p.id)}>
              {p.label}
            </Chip>
          ))}
        </div>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={loading ? 'loading' : panel}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: dur.fast }}
          >
            {loading || !results ? (
              <SkeletonRows />
            ) : total === 0 ? (
              <div className="py-10 text-center">
                <p className="type-body text-muted">No results for “{query.trim()}”.</p>
                <button
                  type="button"
                  onClick={() => onPick(query, 'ask')}
                  className="mt-4 h-11 rounded-xl bg-gold px-5 type-meta font-semibold text-on-gold"
                >
                  Ask Delve instead
                </button>
              </div>
            ) : (
              <ResultSections results={results} panel={panel} onSeeAll={setPanel} />
            )}
          </motion.div>
        </AnimatePresence>
      </>
    )
  }

  const live = (
    <p className="sr-only" aria-live="polite">
      {results ? `${total} results` : ''}
    </p>
  )

  if (desktop) {
    return (
      <>
        <motion.div
          aria-hidden
          onClick={onClose}
          className="fixed inset-0 z-40 bg-scrim backdrop-blur-sm"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: dur.base }}
        />
        <motion.div
          className="fixed inset-x-0 top-[calc(12vh+68px)] z-40 mx-auto max-h-[70vh] w-[min(720px,calc(100vw-24px))] overflow-y-auto rounded-2xl bg-surface px-4 pb-4 shadow-float"
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0, transition: { duration: dur.base, ease: ease.out } }}
          exit={{ opacity: 0, y: -8, transition: { duration: dur.fast, ease: ease.in } }}
        >
          {live}
          {body}
        </motion.div>
      </>
    )
  }

  // mobile: grows upward from the dock; sized to the visual viewport so the keyboard never hides it
  return (
    <motion.div
      className="fixed inset-x-0 z-40 flex flex-col bg-bg"
      style={{ top: 'var(--vv-top, 0px)', height: 'var(--vv-h, 100dvh)' }}
      initial={reduced ? { opacity: 0 } : { clipPath: 'inset(100% 0% 0% 0% round 28px)' }}
      animate={
        reduced
          ? { opacity: 1, transition: { duration: 0.12 } }
          : {
              clipPath: 'inset(0% 0% 0% 0% round 0px)',
              transition: { duration: dur.slow, ease: ease.out },
            }
      }
      exit={
        reduced
          ? { opacity: 0, transition: { duration: 0.12 } }
          : {
              clipPath: 'inset(100% 0% 0% 0% round 28px)',
              transition: { duration: dur.base, ease: ease.in },
            }
      }
    >
      <motion.div
        onPanEnd={onSwipeDown}
        style={{ touchAction: 'pan-x' }}
        className="flex h-[calc(env(safe-area-inset-top)+20px)] shrink-0 items-end justify-center"
      >
        <span className="h-1 w-9 rounded-full bg-hairline" aria-hidden />
      </motion.div>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-[calc(56px+28px+env(safe-area-inset-bottom))]">
        {live}
        {body}
      </div>
    </motion.div>
  )
}

function Section({
  label,
  action,
  children,
}: {
  label: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="py-3">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="type-micro text-muted">{label}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

function Chip({
  selected,
  onClick,
  children,
}: {
  selected?: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <motion.button
      type="button"
      whileTap={{ scale: 0.97 }}
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
      aria-pressed={selected}
      className={`flex h-9 shrink-0 items-center gap-1.5 rounded-lg border px-3 type-meta ${
        selected
          ? 'border-transparent bg-gold-soft font-medium text-gold-text'
          : 'border-hairline text-text'
      }`}
    >
      {children}
    </motion.button>
  )
}

function SuggestionList({ items, onPick }: { items: string[]; onPick: (t: string) => void }) {
  return (
    <ul className="divide-y divide-hairline">
      {items.map((t) => (
        <li key={t}>
          <button
            type="button"
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => onPick(t)}
            className="w-full py-3 text-left type-body"
          >
            {t}
          </button>
        </li>
      ))}
    </ul>
  )
}

function SkeletonRows() {
  return (
    <div className="space-y-5 py-2" aria-hidden>
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="space-y-2">
          <div className="skeleton h-4 w-4/5" />
          <div className="skeleton h-3 w-1/2" />
        </div>
      ))}
    </div>
  )
}

function ResultSections({
  results,
  panel,
  onSeeAll,
}: {
  results: Results
  panel: Panel
  onSeeAll: (p: Panel) => void
}) {
  const take = <T,>(items: T[]) => (panel === 'all' ? items.slice(0, 3) : items)
  const show = (p: Panel) =>
    (panel === 'all' || panel === p) && results[p as keyof Results].length > 0
  const seeAll = (p: Panel, n: number) =>
    panel === 'all' && n > 3 ? (
      <button type="button" className="type-meta text-gold-text" onClick={() => onSeeAll(p)}>
        See all
      </button>
    ) : undefined

  return (
    <>
      {show('papers') && (
        <Section label="Papers" action={seeAll('papers', results.papers.length)}>
          {take(results.papers).map((p) => (
            <PaperRow key={p.id} paper={p} />
          ))}
        </Section>
      )}
      {show('library') && (
        <Section
          label="From the Chanakya library"
          action={seeAll('library', results.library.length)}
        >
          {take(results.library).map((p) => (
            <PaperRow key={p.id} paper={p} />
          ))}
        </Section>
      )}
      {show('people') && (
        <Section label="People" action={seeAll('people', results.people.length)}>
          {take(results.people).map((u) => (
            <div key={u.id} className="flex items-center gap-3 py-2.5">
              <Initials name={u.name} />
              <div className="min-w-0">
                <p className="truncate type-body font-medium">{u.name}</p>
                <p className="truncate type-meta text-muted">{u.reason}</p>
              </div>
            </div>
          ))}
        </Section>
      )}
      {show('posts') && (
        <Section label="Posts" action={seeAll('posts', results.posts.length)}>
          {take(results.posts).map((p) => (
            <div key={p.id} className="flex gap-3 py-2.5">
              <Initials name={p.author} />
              <div className="min-w-0">
                <p className="type-meta">
                  <span className="font-medium text-text">{p.author}</span>{' '}
                  <span className="text-muted">@{p.handle}</span>
                </p>
                <p className="line-clamp-2 type-body">{p.body}</p>
                <p className="tabular type-meta text-muted">{p.replies} replies</p>
              </div>
            </div>
          ))}
        </Section>
      )}
    </>
  )
}

function PaperRow({ paper }: { paper: Paper }) {
  return (
    <div className="py-2.5">
      <p className="line-clamp-2 type-paper-title">{paper.title}</p>
      <p className="mt-0.5 truncate type-meta text-muted">
        {paper.authors} · {paper.venue} · {paper.year}
      </p>
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        {paper.sources.map((s) => (
          <span
            key={s}
            className="rounded-md border border-hairline px-1.5 py-0.5 type-micro text-muted"
          >
            {s}
          </span>
        ))}
        {paper.savedBy !== undefined && (
          <span className="tabular type-meta text-muted">· saved by {paper.savedBy}</span>
        )}
      </div>
    </div>
  )
}

function Initials({ name }: { name: string }) {
  const initials = name
    .split(' ')
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
  return (
    <span
      className="grid size-9 shrink-0 place-items-center rounded-full bg-surface-2 type-meta font-medium text-muted"
      aria-hidden
    >
      {initials}
    </span>
  )
}

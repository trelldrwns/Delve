import { useQuery } from '@tanstack/react-query'
import { AnimatePresence, motion, useReducedMotion, type PanInfo } from 'motion/react'
import { Info, Sparkles } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { api, must } from '../api/client'
import { dur, ease } from '../design/motion'
import {
  clearRecent,
  demoMode,
  logClick,
  PREVIEW,
  pushRecent,
  readRecent,
  useSearch,
  type Explain,
  type Panel,
  type ResultPanel,
  type SearchOut,
} from '../features/search/useSearch'
import { PaperCard } from './PaperCard'
import { PersonRow } from './PersonRow'
import { PostItem } from './PostItem'

export type SearchMode = 'search' | 'ask'

const PANELS: { id: Panel; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'papers', label: 'Papers' },
  { id: 'library', label: 'Library' },
  { id: 'people', label: 'People' },
  { id: 'posts', label: 'Posts' },
]

// survives the surface closing behind a result, so Back restores the panel and scroll position
const memory = { q: '', panel: 'all' as Panel, scroll: 0 }

type Props = {
  query: string
  mode: SearchMode
  asked: string | null
  desktop: boolean
  onClose: () => void
  onPick: (text: string, mode: SearchMode) => void
  onSwipeDown: (e: PointerEvent, info: PanInfo) => void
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
  const [panel, setPanel] = useState<Panel>(() =>
    memory.q === query.trim() ? memory.panel : 'all',
  )
  const search = useSearch(mode === 'search' ? query : '', panel)
  const data = search.data
  const scrollRef = useRef<HTMLDivElement>(null)
  const restored = useRef(false)

  useEffect(() => {
    memory.q = search.q
    memory.panel = panel
  }, [search.q, panel])
  useEffect(() => {
    const el = scrollRef.current
    return () => {
      memory.scroll = el?.scrollTop ?? 0
    }
  }, [])
  useLayoutEffect(() => {
    if (restored.current || !data || !scrollRef.current) return
    restored.current = true
    if (memory.q === data.query) scrollRef.current.scrollTop = memory.scroll
  }, [data])

  const total = data
    ? data.papers.length + data.library.length + data.people.length + data.posts.length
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
      <TryAsking onPick={(t) => onPick(t, 'ask')} />
    )
  } else if (!query.trim()) {
    body = <BeforeTyping onPick={onPick} />
  } else {
    const loading = !data || (search.pending && data.query !== query.trim())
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
            {search.isError && !data ? (
              <div className="py-10 text-center">
                <p className="type-body text-muted">Search is unavailable right now.</p>
                <button
                  type="button"
                  onClick={() => void search.refetch()}
                  className="mt-4 h-11 rounded-xl border border-hairline px-5 type-meta font-semibold"
                >
                  Try again
                </button>
              </div>
            ) : loading ? (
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
              <ResultSections data={data} panel={panel} onSeeAll={setPanel} />
            )}
          </motion.div>
        </AnimatePresence>
      </>
    )
  }

  const live = (
    <p className="sr-only" aria-live="polite">
      {data && mode === 'search' && query.trim() ? `${total} results` : ''}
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
          ref={scrollRef}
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
      <div
        ref={scrollRef}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-[calc(56px+28px+env(safe-area-inset-bottom))]"
      >
        {live}
        {body}
      </div>
    </motion.div>
  )
}

// ---------- before typing ----------

function useTopics() {
  return useQuery({
    queryKey: ['topics'],
    queryFn: () => must(api.GET('/api/topics')),
    staleTime: 5 * 60_000,
  })
}

function BeforeTyping({ onPick }: { onPick: (text: string, mode: SearchMode) => void }) {
  const [recent, setRecent] = useState(readRecent)
  const topics = useTopics().data ?? []
  // trending (F7) first, highest score; then followed, then the most followed
  const trending = topics
    .filter((t) => t.trending)
    .sort((a, b) => (b.trend_score ?? 0) - (a.trend_score ?? 0))
    .slice(0, 5)
  const chips = topics
    .filter((t) => !t.trending)
    .sort((a, b) => Number(b.followed) - Number(a.followed) || b.followers - a.followers)
    .slice(0, 8)
  return (
    <>
      {recent.length > 0 && (
        <Section
          label="Recent"
          action={
            <button
              type="button"
              className="type-meta text-muted"
              onClick={() => {
                clearRecent()
                setRecent([])
              }}
            >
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
      {trending.length > 0 && (
        <Section label="Trending">
          <div className="flex flex-wrap gap-2">
            {trending.map((t) => (
              <Chip key={t.id} onClick={() => onPick(t.name, 'search')}>
                <Sparkles size={14} className="text-gold" aria-hidden />
                {t.name}
              </Chip>
            ))}
          </div>
        </Section>
      )}
      {chips.length > 0 && (
        <Section label="Topics">
          <div className="flex flex-wrap gap-2">
            {chips.map((t) => (
              <Chip key={t.id} onClick={() => onPick(t.name, 'search')}>
                {t.name}
              </Chip>
            ))}
          </div>
        </Section>
      )}
      <TryAsking onPick={(t) => onPick(t, 'ask')} />
    </>
  )
}

function TryAsking({ onPick }: { onPick: (t: string) => void }) {
  const mine = (useTopics().data ?? []).filter((t) => t.followed).map((t) => t.name)
  const [a, b] = [...mine, 'retrieval-augmented generation', 'graph neural networks']
  const items = [
    `What are the open problems in ${a}?`,
    `Which methods are used most in ${b}?`,
    'How does PageRank rank research papers?',
  ]
  return (
    <Section label="Try asking">
      <SuggestionList items={items} onPick={onPick} />
    </Section>
  )
}

// ---------- results ----------

function ResultSections({
  data,
  panel,
  onSeeAll,
}: {
  data: SearchOut
  panel: Panel
  onSeeAll: (p: Panel) => void
}) {
  const take = <T,>(items: T[]) => (panel === 'all' ? items.slice(0, PREVIEW) : items)
  const show = (p: ResultPanel) => (panel === 'all' || panel === p) && data[p].length > 0
  const seeAll = (p: ResultPanel) =>
    panel === 'all' && data[p].length > PREVIEW ? (
      <button type="button" className="type-meta text-gold-text" onClick={() => onSeeAll(p)}>
        See all
      </button>
    ) : undefined
  const hit = (p: ResultPanel, id: string, i: number, explain: Explain, child: ReactNode) => (
    <Hit key={id} q={data.query} panel={p} id={id} rank={i + 1} explain={explain}>
      {child}
    </Hit>
  )

  return (
    <>
      {show('papers') && (
        <Section label="Papers" action={seeAll('papers')}>
          {take(data.papers).map((h, i) =>
            hit('papers', h.paper.id, i, h.explain, <PaperCard paper={h.paper} />),
          )}
        </Section>
      )}
      {show('library') && (
        <Section label="From the Chanakya library" action={seeAll('library')}>
          {take(data.library).map((h, i) =>
            hit('library', h.paper.id, i, h.explain, <PaperCard paper={h.paper} />),
          )}
        </Section>
      )}
      {show('people') && (
        <Section label="People" action={seeAll('people')}>
          {take(data.people).map((h, i) =>
            hit('people', h.person.user.id, i, h.explain, <PersonRow person={h.person} />),
          )}
        </Section>
      )}
      {show('posts') && (
        <Section label="Posts" action={seeAll('posts')}>
          {take(data.posts).map((h, i) =>
            hit('posts', h.post.id, i, h.explain, <PostItem post={h.post} />),
          )}
        </Section>
      )}
    </>
  )
}

/** One result: logs `search_click` when it is opened (not on its Save/Follow/Upvote buttons). */
function Hit({
  q,
  panel,
  id,
  rank,
  explain,
  children,
}: {
  q: string
  panel: ResultPanel
  id: string
  rank: number
  explain: Explain
  children: ReactNode
}) {
  const [why, setWhy] = useState(false)
  const demo = demoMode()
  return (
    <div
      className="relative"
      onClickCapture={(e) => {
        if ((e.target as HTMLElement).closest('button')) return
        logClick(q, panel, id, rank)
        pushRecent(q)
      }}
    >
      {children}
      {demo && (
        <div className="-mt-2 pb-2">
          <button
            type="button"
            aria-expanded={why}
            onClick={() => setWhy(!why)}
            className="flex items-center gap-1 type-micro text-muted"
          >
            <Info size={12} aria-hidden /> Why this result?
          </button>
          {why && <ExplainLine e={explain} />}
        </div>
      )}
    </div>
  )
}

function ExplainLine({ e }: { e: Explain }) {
  if (e.exact) return <p className="mt-1 type-micro text-muted">Exact DOI / arXiv ID match</p>
  const parts = [
    `BM25 ${e.bm25_rank ? `#${e.bm25_rank}` : '–'}`,
    `Dense ${e.dense_rank ? `#${e.dense_rank}` : '–'}`,
    `RRF ${e.rrf.toFixed(4)}`,
    e.boost ? `PageRank ${e.boost.toFixed(2)}` : null,
    e.prior ? `Saves ${e.prior.toFixed(2)}` : null,
    `Final ${e.final.toFixed(4)}`,
  ]
  return (
    <p className="mt-1 rounded-lg bg-surface-2 px-2 py-1.5 tabular type-micro text-muted">
      {parts.filter(Boolean).join(' · ')}
    </p>
  )
}

// ---------- primitives ----------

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

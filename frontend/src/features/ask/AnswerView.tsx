import { motion, useReducedMotion } from 'motion/react'
import { Bookmark, BookmarkCheck, Cpu, RotateCcw } from 'lucide-react'
import { Fragment, useRef, useState } from 'react'
import { Link } from 'react-router'
import { nameCase } from '../../lib/format'
import { useToggleSave } from '../library/useSave'
import { usePrefetchPaper } from '../papers/queries'
import { useAsk, type Passage } from './useAsk'

const PROVIDER: Record<string, string> = {
  gemini: 'Gemini',
  ollama: 'Local model',
  extractive: 'Extractive (no model)',
}

/** Ask mode's answer view (DESIGN.md §6.2): echo, streamed answer with citation chips,
 *  a strip of passage cards, and the provider footer. */
export function AnswerView({ question }: { question: string }) {
  const ask = useAsk(question)
  const [active, setActive] = useState<number | null>(null)
  const cards = useRef(new Map<number, HTMLElement>())
  const reduced = useReducedMotion()

  const show = (n: number) => {
    setActive(n)
    cards.current.get(n)?.scrollIntoView({
      behavior: reduced ? 'auto' : 'smooth',
      block: 'nearest',
      inline: 'center',
    })
  }

  const { status, passages, done } = ask
  const valid = new Set(passages.map((p) => p.n))
  return (
    <div className="py-4">
      <p className="type-title">{question}</p>

      <div className="mt-3 min-h-16" aria-live="polite" aria-busy={status !== 'done'}>
        {status === 'error' ? (
          <div>
            <p className="type-body text-muted">{ask.error}</p>
            <button
              type="button"
              onClick={ask.retry}
              className="mt-3 h-11 rounded-xl border border-hairline px-5 type-meta font-semibold"
            >
              Try again
            </button>
          </div>
        ) : !ask.text ? (
          <div className="space-y-2 py-1">
            <p className="type-meta text-muted">{waitLine(status, ask.trying)}</p>
            <div className="skeleton h-4 w-11/12" />
            <div className="skeleton h-4 w-4/5" />
            <div className="skeleton h-4 w-2/3" />
          </div>
        ) : (
          <Answer text={ask.text} valid={valid} active={active} onCite={show} />
        )}
      </div>

      {passages.length > 0 && (
        <section className="mt-5">
          <h2 className="mb-2 type-micro text-muted">
            {ask.abstained ? 'Nearest passages' : 'Passages'}
          </h2>
          <div className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-2">
            {passages.map((p) => (
              <PassageCard
                key={p.chunk_id}
                p={p}
                active={active === p.n}
                cited={!!done?.citations.some((c) => c.n === p.n)}
                refFn={(el) => {
                  if (el) cards.current.set(p.n, el)
                  else cards.current.delete(p.n)
                }}
              />
            ))}
          </div>
        </section>
      )}

      {done && !done.abstained && done.provider && (
        <footer className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-3">
          <p className="flex items-center gap-1.5 type-meta text-muted">
            <Cpu size={14} aria-hidden />
            {PROVIDER[done.provider] ?? done.provider}
            {done.model && done.provider !== 'extractive' ? ` · ${done.model}` : ''}
            {done.cached ? ' · cached' : ''}
          </p>
          {done.provider === 'gemini' && (
            <button
              type="button"
              onClick={ask.regenerateLocal}
              className="flex h-9 items-center gap-1.5 rounded-lg border border-hairline px-3 type-meta"
            >
              <RotateCcw size={14} aria-hidden />
              Regenerate with local model
            </button>
          )}
        </footer>
      )}
    </div>
  )
}

const TRYING: Record<string, string> = {
  gemini: 'asking Gemini',
  ollama: 'asking the local model',
  extractive: 'picking the closest sentences',
}
const FAILED: Record<string, string> = { gemini: 'Gemini', ollama: 'The local model' }

/** What the answer area says while no text has arrived yet. */
function waitLine(status: string, trying: { provider: string; previous: string | null } | null) {
  if (status === 'retrieving') return 'Searching the library…'
  if (!trying) return 'Reading the passages…'
  const now = TRYING[trying.provider] ?? `asking ${trying.provider}`
  if (!trying.previous) return `${now[0].toUpperCase()}${now.slice(1)}…`
  return `${FAILED[trying.previous] ?? trying.previous} isn't answering, ${now}…`
}

const CITE = /(\[\d+\])/

function Answer({
  text,
  valid,
  active,
  onCite,
}: {
  text: string
  valid: Set<number>
  active: number | null
  onCite: (n: number) => void
}) {
  // words keep their index as key while text is appended, so only new words mount (and fade in)
  return (
    <div className="space-y-3 type-body">
      {text.split(/\n{2,}/).map((para, pi) => (
        <p key={pi}>
          {para.split(/(\[\d+\]|\s+)/).map((w, wi) => {
            if (!w) return null
            const key = `${pi}-${wi}`
            if (CITE.test(w)) {
              const n = Number(w.slice(1, -1))
              return valid.has(n) ? (
                <CitationChip key={key} n={n} active={active === n} onClick={() => onCite(n)} />
              ) : null // never show a citation that has no passage
            }
            return /^\s+$/.test(w) ? (
              <Fragment key={key}>{w}</Fragment>
            ) : (
              <span key={key} className="token-fade">
                {w}
              </span>
            )
          })}
        </p>
      ))}
    </div>
  )
}

function CitationChip({ n, active, onClick }: { n: number; active: boolean; onClick: () => void }) {
  const reduced = useReducedMotion()
  return (
    <motion.button
      type="button"
      onClick={onClick}
      onMouseDown={(e) => e.preventDefault()}
      initial={reduced ? false : { scale: 0.6, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 500, damping: 30 }}
      aria-label={`Passage ${n}`}
      className={`mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full border border-gold px-1.5 align-[1px] tabular type-micro font-semibold text-gold-text ${active ? 'bg-gold-soft' : ''}`}
    >
      {n}
    </motion.button>
  )
}

function PassageCard({
  p,
  active,
  cited,
  refFn,
}: {
  p: Passage
  active: boolean
  cited: boolean
  refFn: (el: HTMLElement | null) => void
}) {
  const save = useToggleSave()
  const [saved, setSaved] = useState(false)
  const warm = usePrefetchPaper()(p.paper_id)
  return (
    <article
      ref={refFn}
      className={`flex w-[min(85%,340px)] shrink-0 snap-center flex-col rounded-2xl border p-3 transition-colors ${
        active ? 'border-gold bg-gold-soft' : 'border-hairline bg-surface'
      }`}
    >
      <p className="flex items-center gap-2 type-micro text-muted">
        <span
          className={`inline-flex h-5 min-w-5 items-center justify-center rounded-full border px-1.5 tabular font-semibold ${cited ? 'border-gold text-gold-text' : 'border-hairline'}`}
        >
          {p.n}
        </span>
        {p.year ?? ''}
      </p>
      <h3 className="mt-1.5 line-clamp-2 type-paper-title">{p.title}</h3>
      {p.authors.length > 0 && (
        <p className="mt-0.5 truncate type-meta text-muted">{p.authors.map(nameCase).join(', ')}</p>
      )}
      <p className="mt-2 line-clamp-6 font-serif text-[15px] leading-[23px] text-text">{p.text}</p>
      <div className="mt-auto flex gap-2 pt-3">
        <Link
          to={`/paper/${p.paper_id}`}
          {...warm}
          className="flex h-9 items-center rounded-lg border border-hairline px-3 type-meta font-medium"
        >
          Open paper
        </Link>
        <button
          type="button"
          disabled={saved || save.isPending}
          onClick={() =>
            save.mutate({ id: p.paper_id, saved: true }, { onSuccess: () => setSaved(true) })
          }
          className="flex h-9 items-center gap-1.5 rounded-lg border border-hairline px-3 type-meta disabled:opacity-60"
        >
          {saved ? <BookmarkCheck size={14} aria-hidden /> : <Bookmark size={14} aria-hidden />}
          {saved ? 'Saved' : 'Save'}
        </button>
      </div>
    </article>
  )
}

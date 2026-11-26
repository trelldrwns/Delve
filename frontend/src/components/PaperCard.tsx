import { Bookmark } from 'lucide-react'
import { motion } from 'motion/react'
import { Link } from 'react-router'
import type { PaperCard as Card } from '../api/types'
import { spring } from '../design/motion'
import { useToggleSave } from '../features/library/useSave'
import { usePrefetchPaper } from '../features/papers/queries'
import { nameCase, plural, SOURCE_LABEL } from '../lib/format'

export function SourceBadges({ sources }: { sources: string[] }) {
  return (
    <span className="flex flex-wrap gap-1">
      {sources.map((s) => (
        <span
          key={s}
          className="rounded-md border border-hairline px-1.5 py-0.5 type-micro text-muted"
        >
          {SOURCE_LABEL[s] ?? s}
        </span>
      ))}
    </span>
  )
}

export function SaveToggle({ paper }: { paper: Card }) {
  const toggle = useToggleSave()
  return (
    <motion.button
      type="button"
      aria-label={paper.saved ? 'Remove from library' : 'Save to library'}
      aria-pressed={paper.saved}
      whileTap={{ scale: 0.92 }}
      onClick={() => toggle.mutate({ id: paper.id, saved: !paper.saved })}
      className={`grid size-11 shrink-0 place-items-center rounded-full ${paper.saved ? 'text-gold' : 'text-muted'}`}
    >
      <motion.span
        key={String(paper.saved)}
        initial={{ scale: paper.saved ? 1.18 : 1 }}
        animate={{ scale: 1 }}
        transition={spring.pop}
      >
        <Bookmark
          size={20}
          strokeWidth={paper.saved ? 2.25 : 1.75}
          fill={paper.saved ? 'currentColor' : 'none'}
        />
      </motion.span>
    </motion.button>
  )
}

function byline(p: Card) {
  const names = p.authors.map(nameCase).join(', ')
  return p.author_count > p.authors.length ? `${names}, et al.` : names
}

/** PaperCard variants (DESIGN.md §8): full (lists), compact (inside posts), row (dense). */
export function PaperCard({
  paper,
  variant = 'full',
}: {
  paper: Card
  variant?: 'full' | 'compact' | 'row'
}) {
  const warm = usePrefetchPaper()(paper.id)
  const meta = [paper.venue, paper.year].filter(Boolean).join(' · ')
  if (variant === 'row') {
    return (
      <Link to={`/paper/${paper.id}`} {...warm} className="flex items-start gap-2 py-2.5">
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 type-paper-title !text-[15px] !leading-5">{paper.title}</p>
          <p className="truncate type-meta text-muted">{meta || byline(paper)}</p>
        </div>
      </Link>
    )
  }
  const compact = variant === 'compact'
  // the save button sits beside the link, not inside it (no nested interactive elements)
  return (
    <div
      className={`flex gap-2 ${compact ? 'mt-3 rounded-2xl border border-hairline p-3' : 'border-b border-hairline py-4'}`}
    >
      <Link to={`/paper/${paper.id}`} {...warm} className="min-w-0 flex-1 space-y-1">
        <p className="line-clamp-2 type-paper-title">{paper.title}</p>
        {paper.authors.length > 0 && (
          <p className="truncate type-meta text-muted">{byline(paper)}</p>
        )}
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 type-meta text-muted">
          {meta && <span>{meta}</span>}
          <SourceBadges sources={paper.sources} />
          {paper.save_count > 0 && (
            <span className="tabular">saved by {plural(paper.save_count, 'member')}</span>
          )}
        </div>
      </Link>
      <SaveToggle paper={paper} />
    </div>
  )
}

/** Title + venue line with no link, for pickers and attachment lists. */
export function PaperLine({ paper }: { paper: Card }) {
  const meta = [paper.venue, paper.year].filter(Boolean).join(' · ')
  return (
    <span className="block py-2.5 pr-10">
      <span className="line-clamp-2 type-paper-title !text-[15px] !leading-5">{paper.title}</span>
      <span className="block truncate type-meta text-muted">{meta || byline(paper)}</span>
    </span>
  )
}

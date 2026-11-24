import { ArrowBigUp, CheckCircle2, MessageCircle, Share } from 'lucide-react'
import { motion } from 'motion/react'
import { Link, useNavigate } from 'react-router'
import type { PostOut } from '../api/types'
import { spring } from '../design/motion'
import { usePrefetchPost } from '../features/posts/hooks'
import { useVote } from '../features/posts/useVote'
import { compact, relTime } from '../lib/format'
import { Avatar, RoleBadge } from './Avatar'
import { Markdown } from './Markdown'
import { PaperCard } from './PaperCard'
import { useToast } from './Toast'

export function UpvoteButton({
  target,
  id,
  voted,
  count,
}: {
  target: 'post' | 'comment'
  id: string
  voted: boolean
  count: number
}) {
  const vote = useVote()
  return (
    <motion.button
      type="button"
      // the visible count is part of the name (WCAG 2.5.3); aria-pressed carries the state
      aria-label={`Upvote, ${compact(count)}`}
      aria-pressed={voted}
      whileTap={{ scale: 0.92 }}
      onClick={() => vote.mutate({ target, id, voted: !voted })}
      className={`-ml-2 flex h-11 min-w-11 items-center gap-1 rounded-full px-2 type-meta tabular ${voted ? 'text-gold' : 'text-muted'}`}
    >
      <motion.span
        key={String(voted)}
        initial={{ scale: voted ? 1.18 : 1 }}
        animate={{ scale: 1 }}
        transition={spring.pop}
      >
        <ArrowBigUp
          size={20}
          strokeWidth={voted ? 2.25 : 1.75}
          fill={voted ? 'currentColor' : 'none'}
        />
      </motion.span>
      {count > 0 && compact(count)}
    </motion.button>
  )
}

export function ShareButton({ path, title }: { path: string; title: string }) {
  const toast = useToast()
  return (
    <motion.button
      type="button"
      aria-label="Share"
      whileTap={{ scale: 0.92 }}
      className="grid size-11 place-items-center rounded-full text-muted"
      onClick={async () => {
        const url = `${location.origin}${path}`
        try {
          if (navigator.share) await navigator.share({ title, url })
          else {
            await navigator.clipboard.writeText(url)
            toast('Link copied')
          }
        } catch {
          /* share sheet dismissed */
        }
      }}
    >
      <Share size={20} strokeWidth={1.75} />
    </motion.button>
  )
}

export function AuthorLine({ author, at }: { author: PostOut['author']; at: string }) {
  return (
    <div className="flex min-w-0 items-center gap-1.5 type-meta">
      <Link to={`/u/${author.handle}`} className="truncate font-semibold text-text">
        {author.name}
      </Link>
      <RoleBadge role={author.role} />
      <span className="truncate text-muted">@{author.handle}</span>
      <span className="text-faint">·</span>
      <time dateTime={at} className="shrink-0 text-muted">
        {relTime(at)}
      </time>
    </div>
  )
}

export function TypeBadge({ post }: { post: Pick<PostOut, 'type' | 'is_resolved'> }) {
  if (post.type === 'paper_share') return <span className="type-micro text-muted">Paper</span>
  if (post.type !== 'question') return null
  return post.is_resolved ? (
    <span className="inline-flex items-center gap-1 rounded-md bg-gold-soft px-1.5 py-0.5 type-micro text-gold-text">
      Resolved <CheckCircle2 size={12} strokeWidth={2} aria-hidden />
    </span>
  ) : (
    <span className="rounded-md bg-surface-2 px-1.5 py-0.5 type-micro text-muted">Question</span>
  )
}

/** Threads anatomy (DESIGN.md §8): avatar left, meta, optional title, body, attachment, actions. */
export function PostItem({ post, full = false }: { post: PostOut; full?: boolean }) {
  const navigate = useNavigate()
  const href = `/post/${post.id}`
  const warm = usePrefetchPost()(post.id)
  const Title = full ? 'h1' : 'h2' // feeds sit under the page's h1
  return (
    <article
      {...(full ? {} : warm)}
      // offscreen feed items skip layout and paint (stands in for list virtualisation)
      className={`flex gap-3 border-b border-hairline py-4 ${full ? '' : 'cursor-pointer [contain-intrinsic-size:auto_180px] [content-visibility:auto]'}`}
      onClick={(e) => {
        if (full || (e.target as HTMLElement).closest('a,button')) return
        navigate(href)
      }}
    >
      {/* duplicate of the name link beside it: hidden from the tab order and screen readers */}
      <Link to={`/u/${post.author.handle}`} tabIndex={-1} aria-hidden className="shrink-0">
        <Avatar name={post.author.name} url={post.author.avatar_url} />
      </Link>
      <div className="min-w-0 flex-1">
        <AuthorLine author={post.author} at={post.created_at} />
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
          <TypeBadge post={post} />
          {post.topics.map((t) => (
            <Link
              key={t.id}
              to={`/topic/${t.slug}`}
              className="type-meta text-muted hover:text-text"
            >
              #{t.name}
            </Link>
          ))}
        </div>
        {post.title && (
          <Title className={`mt-1 ${full ? 'type-title' : 'type-body font-semibold'}`}>
            {full ? post.title : <Link to={href}>{post.title}</Link>}
          </Title>
        )}
        <div className="mt-1">
          <Markdown clamp={!full}>{post.body}</Markdown>
        </div>
        {post.attachments.map((p) => (
          <PaperCard key={p.id} paper={p} variant="compact" />
        ))}
        {post.links.map((u) => (
          <a
            key={u}
            href={u}
            target="_blank"
            rel="noopener noreferrer nofollow"
            className="mt-2 block truncate type-meta text-gold-text underline"
          >
            {u}
          </a>
        ))}
        <div className="mt-1 flex items-center gap-2">
          <UpvoteButton target="post" id={post.id} voted={post.voted} count={post.upvote_count} />
          <Link
            to={href}
            aria-label={`${post.comment_count} replies`}
            className="flex h-11 min-w-11 items-center gap-1 rounded-full px-2 type-meta tabular text-muted"
          >
            <MessageCircle size={20} strokeWidth={1.75} />
            {post.comment_count > 0 && compact(post.comment_count)}
          </Link>
          <ShareButton path={href} title={post.title ?? 'A post on Delve'} />
        </div>
      </div>
    </article>
  )
}

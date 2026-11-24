import { ArrowLeft, CheckCircle2, Trash2 } from 'lucide-react'
import { motion } from 'motion/react'
import { useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useNavigate, useParams } from 'react-router'
import type { CommentOut } from '../../api/types'
import { Avatar } from '../../components/Avatar'
import { Button } from '../../components/Field'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { Markdown } from '../../components/Markdown'
import { AuthorLine, PostItem, UpvoteButton } from '../../components/PostItem'
import { useToast } from '../../components/Toast'
import { useMe } from '../auth/useAuth'
import { useComment, useDeleteComment, useDeletePost, usePost, useResolve } from './hooks'

type Node = CommentOut & { children: Node[] }

function buildTree(comments: CommentOut[]): Node[] {
  const byId = new Map<string, Node>(comments.map((c) => [c.id, { ...c, children: [] }]))
  const roots: Node[] = []
  for (const n of byId.values()) {
    const parent = n.parent_id ? byId.get(n.parent_id) : undefined
    if (parent) parent.children.push(n)
    else roots.push(n)
  }
  return roots
}

const count = (n: Node): number => n.children.reduce((s, c) => s + 1 + count(c), 0)

export function BackButton() {
  const navigate = useNavigate()
  return (
    <button
      type="button"
      aria-label="Back"
      onClick={() => (history.length > 1 ? navigate(-1) : navigate('/'))}
      className="-ml-2 grid size-11 place-items-center rounded-full text-text"
    >
      <ArrowLeft size={22} strokeWidth={1.75} />
    </button>
  )
}

export function PostPage() {
  const { id = '' } = useParams()
  const q = usePost(id)
  const { data: me } = useMe()
  const [replyTo, setReplyTo] = useState<CommentOut | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const tree = useMemo(() => buildTree(q.data?.comments ?? []), [q.data])
  const resolve = useResolve(id)
  const del = useDeletePost()
  const navigate = useNavigate()
  const toast = useToast()

  const startReply = (c: CommentOut | null) => {
    setReplyTo(c)
    input.current?.focus() // synchronous in the tap handler so the mobile keyboard opens
  }

  if (q.isPending)
    return (
      <>
        <BackButton />
        <Skeletons n={4} />
      </>
    )
  if (q.isError)
    return (
      <>
        <BackButton />
        <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
      </>
    )
  const { post, can_resolve, can_delete } = q.data

  const nodeProps = {
    answerId: post.resolved_comment_id,
    canResolve: can_resolve,
    meId: me?.id,
    isAdmin: me?.role === 'admin',
    postId: post.id,
    onReply: startReply,
    onResolve: (cid: string | null) => resolve.mutate(cid, { onError: (e) => toast(e.message) }),
  }

  return (
    <div className="pb-28">
      <div className="flex items-center justify-between">
        <BackButton />
        {can_delete && (
          <button
            type="button"
            aria-label="Delete post"
            className="grid size-11 place-items-center rounded-full text-muted"
            onClick={() => {
              if (!window.confirm('Delete this post and its replies?')) return
              del.mutate(post.id, {
                onSuccess: () => {
                  toast('Post deleted')
                  navigate('/commons', { replace: true })
                },
                onError: (e) => toast(e.message),
              })
            }}
          >
            <Trash2 size={20} strokeWidth={1.75} />
          </button>
        )}
      </div>
      <PostItem post={post} full />
      <h2 className="sr-only">Replies</h2>
      {tree.length === 0 ? (
        <EmptyState>Be the first to reply.</EmptyState>
      ) : (
        <div>
          {tree.map((n) => (
            <CommentNode key={n.id} node={n} depth={0} {...nodeProps} />
          ))}
        </div>
      )}
      {/* portalled: the page wrapper is transformed during the push transition, which would
          pin a `fixed` child to the wrapper instead of the viewport */}
      {createPortal(
        <ReplyComposer
          postId={post.id}
          inputRef={input}
          replyTo={replyTo}
          onCancelReply={() => setReplyTo(null)}
        />,
        document.body,
      )}
    </div>
  )
}

type NodeProps = {
  node: Node
  depth: number
  answerId: string | null
  canResolve: boolean
  meId?: string
  isAdmin: boolean
  postId: string
  onReply: (c: CommentOut) => void
  onResolve: (id: string | null) => void
}

/** Threads-style reply: avatar with a thread line to its replies; 2 levels shown, then "view more". */
function CommentNode({ node, depth, ...p }: NodeProps) {
  const [expanded, setExpanded] = useState(false)
  const del = useDeleteComment(p.postId)
  const toast = useToast()
  const isAnswer = p.answerId === node.id
  const hidden = depth >= 1 && !expanded && node.children.length > 0
  return (
    <div className={depth === 0 ? 'border-b border-hairline py-3' : 'pt-3'}>
      <div className="flex gap-3">
        <div className="flex flex-col items-center">
          {/* duplicate of the name link: out of the tab order and hidden from screen readers */}
          <Link to={`/u/${node.author.handle}`} tabIndex={-1} aria-hidden>
            <Avatar
              name={node.author.name}
              url={node.author.avatar_url}
              size={depth ? 'sm' : 'md'}
            />
          </Link>
          {node.children.length > 0 && !hidden && (
            <span className="mt-1 w-0.5 flex-1 rounded-full bg-hairline" aria-hidden />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <AuthorLine author={node.author} at={node.created_at} />
          {isAnswer && (
            <span className="mt-1 inline-flex items-center gap-1 rounded-md bg-gold-soft px-1.5 py-0.5 type-micro text-gold-text">
              Answer <CheckCircle2 size={12} aria-hidden />
            </span>
          )}
          <div className="mt-0.5">
            <Markdown>{node.body}</Markdown>
          </div>
          <div className="flex flex-wrap items-center gap-1">
            <UpvoteButton
              target="comment"
              id={node.id}
              voted={node.voted}
              count={node.upvote_count}
            />
            <button
              type="button"
              onClick={() => p.onReply(node)}
              className="h-11 px-2 type-meta font-medium text-muted"
            >
              Reply
            </button>
            {p.canResolve && (
              <button
                type="button"
                onClick={() => p.onResolve(isAnswer ? null : node.id)}
                className={`h-11 px-2 type-meta font-medium ${isAnswer ? 'text-gold-text' : 'text-muted'}`}
              >
                {isAnswer ? 'Unmark answer' : 'Mark as answer'}
              </button>
            )}
            {(node.author.id === p.meId || p.isAdmin) && (
              <button
                type="button"
                onClick={() =>
                  window.confirm('Delete this reply?') &&
                  del.mutate(node.id, { onError: (e) => toast(e.message) })
                }
                className="h-11 px-2 type-meta text-muted"
              >
                Delete
              </button>
            )}
          </div>
          {hidden ? (
            <button
              type="button"
              onClick={() => setExpanded(true)}
              className="h-9 type-meta font-medium text-muted"
            >
              View {count(node)} more {count(node) === 1 ? 'reply' : 'replies'}
            </button>
          ) : (
            node.children.map((c) => <CommentNode key={c.id} node={c} depth={depth + 1} {...p} />)
          )}
        </div>
      </div>
    </div>
  )
}

/** The reply composer pinned at the bottom (it replaces the dock on this screen). */
function ReplyComposer({
  postId,
  inputRef,
  replyTo,
  onCancelReply,
}: {
  postId: string
  inputRef: React.RefObject<HTMLTextAreaElement | null>
  replyTo: CommentOut | null
  onCancelReply: () => void
}) {
  const [body, setBody] = useState('')
  const comment = useComment(postId)
  const toast = useToast()
  const send = () => {
    if (!body.trim()) return
    comment.mutate(
      { body: body.trim(), parent_id: replyTo?.id ?? null },
      {
        onSuccess: () => {
          setBody('')
          onCancelReply()
          if (inputRef.current) inputRef.current.style.height = 'auto'
        },
        onError: (e) => toast(e.message),
      },
    )
  }
  return (
    <motion.div
      initial={{ y: 24, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      className="kb-ride glass fixed inset-x-0 bottom-0 z-40 border-t border-hairline pb-[env(safe-area-inset-bottom)]"
    >
      <div className="mx-auto max-w-[680px] px-4 py-2 md:px-6 lg:px-8">
        {replyTo && (
          <div className="flex items-center justify-between type-meta text-muted">
            <span>Replying to @{replyTo.author.handle}</span>
            <button type="button" onClick={onCancelReply} className="h-8 px-2">
              Cancel
            </button>
          </div>
        )}
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            send()
          }}
        >
          <textarea
            ref={inputRef}
            value={body}
            rows={1}
            maxLength={10000}
            aria-label="Write a reply"
            placeholder="Write a reply…"
            onChange={(e) => {
              setBody(e.target.value)
              e.target.style.height = 'auto'
              e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) send()
            }}
            className="max-h-40 min-h-11 flex-1 resize-none rounded-xl bg-surface-2 px-4 py-2.5 text-[16px] leading-6 placeholder:text-muted"
          />
          <Button
            type="submit"
            className="!h-11"
            loading={comment.isPending}
            disabled={!body.trim()}
          >
            Reply
          </Button>
        </form>
      </div>
    </motion.div>
  )
}

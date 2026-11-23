import { Link2, Paperclip, X } from 'lucide-react'
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { useNavigate } from 'react-router'
import { api, must } from '../../api/client'
import type { PaperCard as Card, TopicBrief } from '../../api/types'
import { Button } from '../../components/Field'
import { PaperLine } from '../../components/PaperCard'
import { SegmentedControl } from '../../components/SegmentedControl'
import { Sheet } from '../../components/Sheet'
import { useToast } from '../../components/Toast'
import { TopicChip } from '../../components/TopicChip'
import { useResolve, useSaves } from '../library/hooks'
import { useCreatePost, useTopics } from './hooks'

type PostType = 'discussion' | 'question' | 'paper_share'
type Prefill = { topic?: TopicBrief; paper?: Card; type?: PostType }

const ComposeCtx = createContext<(p?: Prefill) => void>(() => undefined)
export const useCompose = () => useContext(ComposeCtx)

const TYPES = [
  { value: 'discussion', label: 'Discussion' },
  { value: 'question', label: 'Question' },
  { value: 'paper_share', label: 'Paper' },
] as const

/** Holds the compose sheet; any screen can open it (the dock, a topic page, a paper page). */
export function ComposeProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [prefill, setPrefill] = useState<Prefill>({})
  const openCompose = useCallback((p?: Prefill) => {
    setPrefill(p ?? {})
    setOpen(true)
  }, [])
  return (
    <ComposeCtx.Provider value={openCompose}>
      {children}
      <ComposeSheet open={open} prefill={prefill} onClose={() => setOpen(false)} />
    </ComposeCtx.Provider>
  )
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}

function ComposeSheet({
  open,
  prefill,
  onClose,
}: {
  open: boolean
  prefill: Prefill
  onClose: () => void
}) {
  const [type, setType] = useState<PostType>('discussion')
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [tags, setTags] = useState<TopicBrief[]>([])
  const [papers, setPapers] = useState<Card[]>([])
  const [tagQuery, setTagQuery] = useState('')
  const [attaching, setAttaching] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const create = useCreatePost()
  const toast = useToast()
  const navigate = useNavigate()
  const topics = useTopics()

  // apply a prefill once per open (draft text is kept otherwise); state adjusted during render
  const [applied, setApplied] = useState<Prefill | null>(null)
  if (open && prefill !== applied) {
    setApplied(prefill)
    const { topic, paper, type: t } = prefill
    if (t) setType(t)
    if (topic && !tags.some((x) => x.id === topic.id)) setTags([...tags, topic].slice(0, 5))
    if (paper) {
      if (!papers.some((x) => x.id === paper.id)) setPapers([...papers, paper])
      if (!t) setType('paper_share')
    }
  }

  // suggested tags: closest topic embeddings to the draft
  const draft = useDebounced(`${title}\n${body}`.trim(), 700)
  const [suggested, setSuggested] = useState<TopicBrief[]>([])
  useEffect(() => {
    if (draft.length < 24) return
    let live = true
    must(api.POST('/api/topics/suggest', { body: { text: draft } }))
      .then((s) => live && setSuggested(s))
      .catch(() => undefined)
    return () => {
      live = false
    }
  }, [draft])

  const matches = useMemo(() => {
    const q = tagQuery.trim().toLowerCase()
    if (!q) return []
    return (topics.data ?? [])
      .filter((t) => t.name.toLowerCase().includes(q) && !tags.some((x) => x.id === t.id))
      .slice(0, 6)
  }, [tagQuery, topics.data, tags])

  const addTag = (t: TopicBrief) => {
    if (tags.length >= 5 || tags.some((x) => x.id === t.id)) return
    setTags([...tags, { id: t.id, slug: t.slug, name: t.name }])
    setTagQuery('')
  }

  const reset = () => {
    setType('discussion')
    setTitle('')
    setBody('')
    setTags([])
    setPapers([])
    setSuggested([])
    setError(null)
  }

  const problem = !body.trim()
    ? 'Write something first.'
    : type === 'question' && !title.trim()
      ? 'Questions need a title.'
      : !tags.length
        ? 'Add at least one topic.'
        : type === 'paper_share' && !papers.length
          ? 'Attach the paper you’re sharing.'
          : null

  const submit = () => {
    if (problem) return setError(problem)
    create.mutate(
      {
        type,
        title: type === 'question' ? title.trim() : null,
        body: body.trim(),
        topic_ids: tags.map((t) => t.id),
        paper_ids: papers.map((p) => p.id),
      },
      {
        onSuccess: (post) => {
          reset()
          onClose()
          toast('Posted to the Commons')
          navigate(`/post/${post.id}`)
        },
        onError: (e) => setError(e.message),
      },
    )
  }

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="New post"
      footer={
        <div className="flex items-center justify-between gap-3">
          <p className="min-w-0 truncate type-meta text-danger" role="status">
            {error}
          </p>
          <Button onClick={submit} loading={create.isPending}>
            Post
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <SegmentedControl<PostType>
          label="Post type"
          value={type}
          options={TYPES}
          onChange={setType}
        />
        {type === 'question' && (
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Your question, in one line"
            maxLength={200}
            aria-label="Question title"
            className="h-12 w-full rounded-xl bg-surface-2 px-4 text-[16px] font-semibold placeholder:font-normal placeholder:text-faint"
          />
        )}
        <textarea
          data-autofocus
          value={body}
          onChange={(e) => {
            setBody(e.target.value)
            setError(null)
            e.target.style.height = 'auto'
            e.target.style.height = `${e.target.scrollHeight}px`
          }}
          placeholder={
            type === 'question'
              ? 'Add context: what have you tried?'
              : 'What are you reading or thinking about?'
          }
          aria-label="Post body (Markdown)"
          rows={4}
          maxLength={20000}
          className="w-full resize-none rounded-xl bg-surface-2 px-4 py-3 text-[16px] leading-6 placeholder:text-faint"
        />
        <p className="-mt-2 type-meta text-faint">
          Markdown works: **bold**, _italic_, lists, links.
        </p>

        <section aria-label="Topics" className="space-y-2">
          <div className="flex flex-wrap gap-2">
            {tags.map((t) => (
              <TopicChip
                key={t.id}
                selected
                onClick={() => setTags(tags.filter((x) => x.id !== t.id))}
              >
                {t.name} <X size={14} aria-label="remove" />
              </TopicChip>
            ))}
            {tags.length < 5 && (
              <input
                value={tagQuery}
                onChange={(e) => setTagQuery(e.target.value)}
                onKeyDown={(e) =>
                  e.key === 'Enter' && matches[0] && (e.preventDefault(), addTag(matches[0]))
                }
                placeholder={tags.length ? 'Add topic' : 'Add 1–5 topics'}
                aria-label="Search topics"
                className="h-9 min-w-32 flex-1 rounded-lg bg-surface-2 px-3 text-[16px] placeholder:text-faint lg:text-[14px]"
              />
            )}
          </div>
          {matches.length > 0 && (
            <div className="flex flex-wrap gap-2">
              {matches.map((t) => (
                <TopicChip key={t.id} onClick={() => addTag(t)}>
                  {t.name}
                </TopicChip>
              ))}
            </div>
          )}
          {suggested.some((s) => !tags.some((t) => t.id === s.id)) && tags.length < 5 && (
            <div className="flex flex-wrap items-center gap-2">
              <span className="type-meta text-muted">Suggested</span>
              {suggested
                .filter((s) => !tags.some((t) => t.id === s.id))
                .map((t) => (
                  <TopicChip key={t.id} onClick={() => addTag(t)}>
                    {t.name}
                  </TopicChip>
                ))}
            </div>
          )}
        </section>

        <section aria-label="Attached papers">
          {papers.map((p) => (
            <div key={p.id} className="relative">
              <PaperLine paper={p} />
              <button
                type="button"
                aria-label={`Remove ${p.title}`}
                onClick={() => setPapers(papers.filter((x) => x.id !== p.id))}
                className="absolute right-0 top-1 grid size-9 place-items-center text-muted"
              >
                <X size={18} />
              </button>
            </div>
          ))}
          {attaching ? (
            <AttachPicker
              exclude={papers.map((p) => p.id)}
              onPick={(p) => {
                setPapers([...papers, p].slice(0, 5))
                setAttaching(false)
              }}
              onCancel={() => setAttaching(false)}
            />
          ) : (
            papers.length < 5 && (
              <Button variant="ghost" className="!h-10 !px-0" onClick={() => setAttaching(true)}>
                <Paperclip size={18} strokeWidth={1.75} /> Attach a paper
              </Button>
            )
          )}
        </section>
      </div>
    </Sheet>
  )
}

/** Attach from your library, or paste a DOI, arXiv ID or link. */
export function AttachPicker({
  exclude,
  onPick,
  onCancel,
}: {
  exclude: string[]
  onPick: (p: Card) => void
  onCancel: () => void
}) {
  const saves = useSaves()
  const resolve = useResolve()
  const [input, setInput] = useState('')
  const items = (saves.data?.pages.flatMap((p) => p.items) ?? []).filter(
    (s) => !exclude.includes(s.paper.id),
  )
  return (
    <div className="space-y-3 rounded-2xl border border-hairline p-3">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (input.trim()) resolve.mutate(input.trim(), { onSuccess: onPick })
        }}
      >
        <label className="flex h-11 flex-1 items-center gap-2 rounded-xl bg-surface-2 px-3">
          <Link2 size={18} className="shrink-0 text-muted" aria-hidden />
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Paste a DOI, arXiv ID or link"
            aria-label="DOI, arXiv ID or link"
            className="min-w-0 flex-1 bg-transparent text-[16px] placeholder:text-faint lg:text-[14px]"
          />
        </label>
        <Button variant="secondary" className="!h-11" loading={resolve.isPending} type="submit">
          Add
        </Button>
      </form>
      {resolve.isError && <p className="type-meta text-danger">{resolve.error.message}</p>}
      {items.length > 0 && <p className="type-micro text-muted">From your library</p>}
      <div className="max-h-56 overflow-y-auto">
        {items.slice(0, 30).map((s) => (
          <button
            key={s.paper.id}
            type="button"
            onClick={() => onPick(s.paper)}
            className="block w-full text-left"
          >
            <PaperLine paper={s.paper} />
          </button>
        ))}
      </div>
      <Button variant="ghost" className="!h-9 !px-0" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  )
}

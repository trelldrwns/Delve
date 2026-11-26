import { Lock, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import type { ChanakyaItem, RecPaper, SavedItem } from '../../api/types'
import { Button, TextField } from '../../components/Field'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { InfiniteList } from '../../components/InfiniteList'
import { PaperCard, SaveToggle } from '../../components/PaperCard'
import { Sheet } from '../../components/Sheet'
import { Pills, TabPanel, Tabs } from '../../components/Tabs'
import { useToast } from '../../components/Toast'
import { plural } from '../../lib/format'
import { usePrefetchPaper } from '../papers/queries'
import { SCHOOLS } from '../people/schools'
import { useTopics } from '../posts/hooks'
import {
  useChanakya,
  useCollections,
  useCreateCollection,
  useFile,
  useRecPapers,
  useResolve,
  useSaves,
} from './hooks'

const TABS = [
  { value: 'saved', label: 'Saved' },
  { value: 'collections', label: 'Collections' },
  { value: 'chanakya', label: 'Chanakya library' },
] as const
type Tab = (typeof TABS)[number]['value']

export function LibraryPage() {
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'saved'
  const [adding, setAdding] = useState(false)
  return (
    <>
      <div className="flex items-center justify-between pb-1 pt-4">
        <h1 className="type-title">Library</h1>
        <Button variant="secondary" className="!h-10" onClick={() => setAdding(true)}>
          <Plus size={18} strokeWidth={1.75} /> Add
        </Button>
      </div>
      <Tabs
        label="Library"
        value={tab}
        tabs={TABS}
        onChange={(t) => setParams(t === 'saved' ? {} : { tab: t }, { replace: true })}
      />
      <TabPanel value={tab} tabs={TABS}>
        {tab === 'saved' && <Saved onAdd={() => setAdding(true)} />}
        {tab === 'collections' && <Collections />}
        {tab === 'chanakya' && <Chanakya />}
      </TabPanel>
      <AddByIdentifier open={adding} onClose={() => setAdding(false)} />
    </>
  )
}

/** Horizontal "For you" rail (F6): recommended papers with the reason each was picked. */
function ForYou() {
  const recs = useRecPapers(10)
  if (recs.isError || (recs.data && recs.data.length === 0)) return null
  return (
    <section aria-label="Recommended for you" className="pt-4">
      <h2 className="mb-2 type-micro text-muted">For you</h2>
      {/* scroll-px: without it snap-start pins the first card to the screen edge, past the gutter */}
      <ul className="-mx-4 flex snap-x snap-mandatory scroll-px-4 gap-3 overflow-x-auto px-4 pb-2 md:-mx-6 md:scroll-px-6 md:px-6 lg:-mx-8 lg:scroll-px-8 lg:px-8">
        {recs.data
          ? recs.data.map((r) => <RailCard key={r.paper.id} rec={r} />)
          : Array.from({ length: 3 }, (_, i) => (
              <li key={i} aria-hidden className="skeleton h-36 w-64 shrink-0 rounded-2xl" />
            ))}
      </ul>
    </section>
  )
}

function RailCard({ rec }: { rec: RecPaper }) {
  const p = rec.paper
  const warm = usePrefetchPaper()(p.id)
  return (
    <li className="flex w-64 shrink-0 snap-start flex-col rounded-2xl border border-hairline p-3">
      <Link to={`/paper/${p.id}`} {...warm} className="min-w-0 flex-1 space-y-1">
        <p className="line-clamp-3 type-paper-title !text-[15px] !leading-5">{p.title}</p>
        <p className="truncate type-meta text-muted">
          {[p.venue, p.year].filter(Boolean).join(' · ')}
        </p>
      </Link>
      <div className="mt-1 flex items-end justify-between gap-1">
        <p className="line-clamp-2 type-meta text-gold-text">{rec.reason}</p>
        <SaveToggle paper={p} />
      </div>
    </li>
  )
}

function Saved({ onAdd }: { onAdd: () => void }) {
  const saves = useSaves()
  return (
    <>
      <ForYou />
      <InfiniteList<SavedItem>
        query={saves}
        skeleton="paper"
        rowKey={(s) => s.save_id}
        render={(s) => (
          <div>
            <PaperCard paper={s.paper} />
            {s.note && (
              <p className="-mt-2 flex gap-1.5 border-b border-hairline pb-3 type-meta text-muted">
                <Lock size={13} className="mt-0.5 shrink-0" aria-label="Private note" /> {s.note}
              </p>
            )}
          </div>
        )}
        empty={
          <EmptyState action={<Button onClick={onAdd}>Paste a DOI</Button>}>
            Save papers from search or paste a DOI.
          </EmptyState>
        }
      />
    </>
  )
}

function Collections() {
  const cols = useCollections()
  const [creating, setCreating] = useState(false)
  if (cols.isPending) return <Skeletons n={4} kind="person" />
  if (cols.isError)
    return <ErrorState message={cols.error.message} onRetry={() => cols.refetch()} />
  return (
    <>
      <div className="py-3">
        <Button variant="secondary" className="!h-10" onClick={() => setCreating(true)}>
          <Plus size={18} strokeWidth={1.75} /> New collection
        </Button>
      </div>
      {cols.data.length === 0 ? (
        <EmptyState>
          Group saved papers into collections. They are private unless you share them.
        </EmptyState>
      ) : (
        <ul>
          {cols.data.map((c) => (
            <li key={c.id}>
              <Link
                to={`/library/c/${c.id}`}
                className="flex items-center justify-between border-b border-hairline py-4"
              >
                <div className="min-w-0">
                  <p className="truncate type-body font-medium">{c.name}</p>
                  <p className="type-meta text-muted">
                    {plural(c.item_count, 'paper')} · {c.is_private ? 'Private' : 'On your profile'}
                  </p>
                </div>
                {c.is_private && <Lock size={16} className="text-muted" aria-hidden />}
              </Link>
            </li>
          ))}
        </ul>
      )}
      <NewCollection open={creating} onClose={() => setCreating(false)} />
    </>
  )
}

export function NewCollection({
  open,
  onClose,
  onCreated,
}: {
  open: boolean
  onClose: () => void
  onCreated?: (id: string) => void
}) {
  const [name, setName] = useState('')
  const [isPrivate, setPrivate] = useState(true)
  const create = useCreateCollection()
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="New collection"
      footer={
        <div className="flex justify-end">
          <Button
            loading={create.isPending}
            disabled={!name.trim()}
            onClick={() =>
              create.mutate(
                { name: name.trim(), is_private: isPrivate },
                {
                  onSuccess: (c) => {
                    setName('')
                    onCreated?.(c.id)
                    onClose()
                  },
                },
              )
            }
          >
            Create
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <TextField
          label="Name"
          value={name}
          maxLength={80}
          onChange={(e) => setName(e.target.value)}
          data-autofocus
        />
        <label className="flex items-center justify-between gap-3 type-body">
          Show on my profile
          <input
            type="checkbox"
            checked={!isPrivate}
            onChange={(e) => setPrivate(!e.target.checked)}
            className="size-5 accent-gold"
          />
        </label>
        {create.isError && <p className="type-meta text-danger">{create.error.message}</p>}
      </div>
    </Sheet>
  )
}

const SORTS = [
  { value: 'saved', label: 'Most saved' },
  { value: 'recent', label: 'Recent' },
  { value: 'trending', label: 'Trending' },
] as const

function Chanakya() {
  const [params, setParams] = useSearchParams()
  const sort = (params.get('sort') as 'saved' | 'recent' | 'trending') || 'saved'
  const school = params.get('school') || undefined
  const topic = params.get('topic') || undefined
  const topics = useTopics()
  const lib = useChanakya({ sort, school, topic })
  const set = (k: string, v?: string) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v)
    else next.delete(k)
    setParams(next, { replace: true })
  }
  return (
    <>
      <Pills
        label="Sort"
        value={sort}
        tabs={SORTS}
        onChange={(v) => set('sort', v === 'saved' ? undefined : v)}
      />
      <div className="flex gap-2 pb-2">
        <select
          aria-label="School"
          value={school ?? ''}
          onChange={(e) => set('school', e.target.value || undefined)}
          className="h-9 min-w-0 flex-1 rounded-lg border border-hairline bg-bg px-2 type-meta"
        >
          <option value="">Any school</option>
          {SCHOOLS.map((s) => (
            <option key={s.slug} value={s.slug}>
              {s.short}
            </option>
          ))}
        </select>
        <select
          aria-label="Topic"
          value={topic ?? ''}
          onChange={(e) => set('topic', e.target.value || undefined)}
          className="h-9 min-w-0 flex-1 rounded-lg border border-hairline bg-bg px-2 type-meta"
        >
          <option value="">Any topic</option>
          {(topics.data ?? []).map((t) => (
            <option key={t.slug} value={t.slug}>
              {t.name}
            </option>
          ))}
        </select>
      </div>
      <InfiniteList<ChanakyaItem>
        key={`${sort}-${school}-${topic}`}
        query={lib}
        skeleton="paper"
        rowKey={(i) => i.paper.id}
        render={(i) => <PaperCard paper={{ ...i.paper, save_count: i.saved_by }} />}
        empty={<EmptyState>Nothing saved here yet.</EmptyState>}
      />
    </>
  )
}

/** Add by URL, DOI or arXiv ID: resolved through the ingestion path, then saved. */
export function AddByIdentifier({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [input, setInput] = useState('')
  const resolve = useResolve()
  const file = useFile()
  const toast = useToast()
  const navigate = useNavigate()
  const busy = resolve.isPending || file.isPending
  const submit = () =>
    resolve.mutate(input.trim(), {
      onSuccess: (paper) =>
        file.mutate(
          { paper_id: paper.id },
          {
            onSuccess: () => {
              setInput('')
              onClose()
              toast('Saved to your library')
              navigate(`/paper/${paper.id}`)
            },
          },
        ),
    })
  const error = resolve.error?.message ?? file.error?.message
  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Add to library"
      footer={
        <div className="flex justify-end">
          <Button loading={busy} disabled={input.trim().length < 3} onClick={submit}>
            Add and save
          </Button>
        </div>
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (input.trim().length >= 3) submit()
        }}
        className="space-y-3"
      >
        <TextField
          label="DOI, arXiv ID or link"
          placeholder="10.48550/arXiv.1706.03762 · 1706.03762 · https://…"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          data-autofocus
          autoCapitalize="off"
          autoCorrect="off"
          spellCheck={false}
        />
        <p className="type-meta text-muted">
          DOIs are looked up in OpenAlex and arXiv IDs in arXiv. Other links keep their title and
          summary only. If the paper is already in Delve, you get the existing record.
        </p>
        {error && (
          <p className="type-meta text-danger" role="alert">
            {error}
          </p>
        )}
      </form>
    </Sheet>
  )
}

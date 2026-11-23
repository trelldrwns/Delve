import { useQuery } from '@tanstack/react-query'
import { ExternalLink, FolderPlus, MessageSquarePlus } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { api, must } from '../../api/client'
import type { PaperCard as Card, PaperDetail } from '../../api/types'
import { Button } from '../../components/Field'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { PaperCard, SaveToggle, SourceBadges } from '../../components/PaperCard'
import { PersonRow } from '../../components/PersonRow'
import { PostItem } from '../../components/PostItem'
import { Sheet } from '../../components/Sheet'
import { useToast } from '../../components/Toast'
import { compact, plural } from '../../lib/format'
import { useCollections, useFile, useUnfile } from '../library/hooks'
import { NewCollection } from '../library/LibraryPage'
import { NoteEditor } from '../library/NoteEditor'
import { useCompose } from '../posts/Compose'
import { BackButton } from '../posts/PostPage'

export function usePaper(id: string) {
  return useQuery({
    queryKey: ['paper', id],
    queryFn: () => must(api.GET('/api/papers/{paper_id}', { params: { path: { paper_id: id } } })),
  })
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-8">
      <h2 className="mb-1 type-micro text-muted">{title}</h2>
      {children}
    </section>
  )
}

export function PaperPage() {
  const { id = '' } = useParams()
  const q = usePaper(id)
  const [filing, setFiling] = useState(false)
  const compose = useCompose()

  if (q.isPending)
    return (
      <>
        <BackButton />
        <Skeletons n={1} kind="paper" />
        <Skeletons n={3} />
      </>
    )
  if (q.isError)
    return (
      <>
        <BackButton />
        <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
      </>
    )
  const d: PaperDetail = q.data
  const p = d.card
  const link =
    p.url ??
    (d.doi ? `https://doi.org/${d.doi}` : d.arxiv_id ? `https://arxiv.org/abs/${d.arxiv_id}` : null)

  return (
    <article className="pb-8">
      <BackButton />
      <p className="type-micro text-muted">
        {p.kind === 'link' ? 'Link' : p.kind === 'article' ? 'Article' : 'Paper'}
      </p>
      <h1 className="mt-1 font-serif text-[26px] font-medium leading-8 lg:text-[30px] lg:leading-9">
        {p.title}
      </h1>
      <p className="mt-3 type-body">
        {d.authors.length === 0
          ? null
          : d.authors.slice(0, 12).map((a, i) => (
              <span key={`${a.name}-${i}`}>
                {i > 0 && ', '}
                {a.member ? (
                  <Link
                    to={`/u/${a.member.handle}`}
                    className="font-medium text-gold-text underline decoration-1 underline-offset-2"
                  >
                    {a.name}
                  </Link>
                ) : (
                  a.name
                )}
              </span>
            ))}
        {d.authors.length > 12 && (
          <span className="text-muted">, and {d.authors.length - 12} more</span>
        )}
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-2 type-meta text-muted">
        {[p.venue, p.year].filter(Boolean).join(' · ')}
        <SourceBadges sources={p.sources} />
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="flex items-center rounded-xl border border-hairline pr-3">
          <SaveToggle paper={p} />
          <span className="type-meta font-medium">{p.saved ? 'Saved' : 'Save'}</span>
        </div>
        <Button variant="secondary" className="!h-11" onClick={() => setFiling(true)}>
          <FolderPlus size={18} strokeWidth={1.75} /> Add to collection
        </Button>
        <Button variant="secondary" className="!h-11" onClick={() => compose({ paper: p })}>
          <MessageSquarePlus size={18} strokeWidth={1.75} /> Discuss
        </Button>
        {link && (
          <a
            href={link}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 items-center gap-1.5 px-2 type-meta font-medium text-muted"
          >
            <ExternalLink size={16} strokeWidth={1.75} /> Open
          </a>
        )}
      </div>
      <p className="mt-3 type-meta text-muted tabular">
        {p.save_count > 0
          ? `Saved by ${plural(p.save_count, 'member')}`
          : 'Not saved by anyone yet'}{' '}
        · cited {compact(d.cited_by_count)} times
      </p>
      {d.my_save && (
        <div className="mt-2 rounded-xl bg-surface-2 px-3">
          <NoteEditor saveId={d.my_save.save_id} note={d.my_save.note} />
        </div>
      )}

      {d.abstract ? (
        <p className="mt-6 whitespace-pre-line type-abstract">{d.abstract}</p>
      ) : (
        <p className="mt-6 type-body text-muted">No abstract available.</p>
      )}

      {d.topics.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {d.topics.map((t) => (
            <Link
              key={t.id}
              to={`/topic/${t.slug}`}
              className="rounded-lg border border-hairline px-3 py-1.5 type-meta"
            >
              {t.name}
            </Link>
          ))}
        </div>
      )}

      {d.also_saved.length > 0 && (
        <Section title="Members who saved this also saved">
          {d.also_saved.map((c) => (
            <PaperCard key={c.id} paper={c} variant="row" />
          ))}
        </Section>
      )}

      <Section title="Discussions">
        {d.related_posts.length === 0 ? (
          <EmptyState
            action={<Button onClick={() => compose({ paper: p })}>Start a discussion</Button>}
          >
            No one has discussed this yet.
          </EmptyState>
        ) : (
          d.related_posts.map((post) => <PostItem key={post.id} post={post} />)
        )}
      </Section>

      {d.members.length > 0 && (
        <Section title="Members working on this">
          {d.members.map((m) => (
            <PersonRow key={m.user.id} person={m} showFollow={false} />
          ))}
        </Section>
      )}

      <CitationList title={`Cites · ${d.cites_count} in Delve`} cards={d.cites} />
      <CitationList title={`Cited by · ${d.cited_by_in_corpus} in Delve`} cards={d.cited_by} />

      <AddToCollection
        paper={p}
        inCollections={d.my_save?.collection_ids ?? []}
        open={filing}
        onClose={() => setFiling(false)}
      />
    </article>
  )
}

function CitationList({ title, cards }: { title: string; cards: Card[] }) {
  if (!cards.length) return null
  return (
    <Section title={title}>
      {cards.map((c) => (
        <PaperCard key={c.id} paper={c} variant="row" />
      ))}
    </Section>
  )
}

function AddToCollection({
  paper,
  inCollections,
  open,
  onClose,
}: {
  paper: Card
  inCollections: string[]
  open: boolean
  onClose: () => void
}) {
  const cols = useCollections()
  const file = useFile()
  const unfile = useUnfile()
  const toast = useToast()
  const [creating, setCreating] = useState(false)
  return (
    <>
      <Sheet open={open && !creating} onClose={onClose} title="Add to collection">
        {cols.isPending ? (
          <Skeletons n={3} kind="person" />
        ) : cols.isError ? (
          <ErrorState onRetry={() => cols.refetch()} />
        ) : (
          <ul>
            {cols.data.map((c) => {
              const on = inCollections.includes(c.id)
              return (
                <li key={c.id}>
                  <label className="flex h-12 items-center justify-between gap-3 type-body">
                    <span className="truncate">{c.name}</span>
                    <input
                      type="checkbox"
                      checked={on}
                      className="size-5 accent-gold"
                      onChange={() =>
                        on
                          ? unfile.mutate({ paperId: paper.id, collectionId: c.id })
                          : file.mutate(
                              { paper_id: paper.id, collection_id: c.id },
                              {
                                onSuccess: () => toast(`Added to ${c.name}`),
                                onError: (e) => toast(e.message),
                              },
                            )
                      }
                    />
                  </label>
                </li>
              )
            })}
          </ul>
        )}
        <Button variant="ghost" className="!px-0" onClick={() => setCreating(true)}>
          <FolderPlus size={18} strokeWidth={1.75} /> New collection
        </Button>
      </Sheet>
      <NewCollection
        open={creating}
        onClose={() => setCreating(false)}
        onCreated={(cid) => file.mutate({ paper_id: paper.id, collection_id: cid })}
      />
    </>
  )
}

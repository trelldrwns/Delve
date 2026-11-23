import { Lock, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { EmptyState, ErrorState, Skeletons } from '../../components/EmptyState'
import { PaperCard } from '../../components/PaperCard'
import { useToast } from '../../components/Toast'
import { plural } from '../../lib/format'
import { BackButton } from '../posts/PostPage'
import { useCollection, useDeleteCollection, useUnfile, useUpdateCollection } from './hooks'
import { NoteEditor } from './NoteEditor'

export function CollectionPage() {
  const { id = '' } = useParams()
  const q = useCollection(id)
  const update = useUpdateCollection(id)
  const del = useDeleteCollection()
  const unfile = useUnfile()
  const toast = useToast()
  const navigate = useNavigate()
  const [name, setName] = useState<string | null>(null)

  if (q.isPending)
    return (
      <>
        <BackButton />
        <Skeletons n={4} kind="paper" />
      </>
    )
  if (q.isError)
    return (
      <>
        <BackButton />
        <ErrorState message={q.error.message} onRetry={() => q.refetch()} />
      </>
    )
  const { collection: c, items, is_mine } = q.data

  return (
    <>
      <div className="flex items-center justify-between">
        <BackButton />
        {is_mine && (
          <button
            type="button"
            aria-label="Delete collection"
            className="grid size-11 place-items-center rounded-full text-muted"
            onClick={() =>
              window.confirm('Delete this collection? Its papers stay in Saved.') &&
              del.mutate(c.id, {
                onSuccess: () => navigate('/library?tab=collections', { replace: true }),
              })
            }
          >
            <Trash2 size={20} strokeWidth={1.75} />
          </button>
        )}
      </div>
      {is_mine && name !== null ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim())
              update.mutate({ name: name.trim() }, { onSuccess: () => setName(null) })
          }}
        >
          <input
            autoFocus
            value={name}
            maxLength={80}
            aria-label="Collection name"
            onChange={(e) => setName(e.target.value)}
            onBlur={() => setName(null)}
            className="w-full bg-transparent type-display"
          />
        </form>
      ) : (
        <h1 className="type-display">
          {is_mine ? (
            <button
              type="button"
              onClick={() => setName(c.name)}
              className="text-left"
              aria-label={`Rename ${c.name}`}
            >
              {c.name}
            </button>
          ) : (
            c.name
          )}
        </h1>
      )}
      <p className="mt-1 type-meta text-muted">
        {plural(c.item_count, 'paper')} ·{' '}
        {is_mine ? (
          'yours'
        ) : (
          <Link to={`/u/${c.owner.handle}`} className="underline">
            {c.owner.name}
          </Link>
        )}
      </p>
      {c.description && <p className="mt-2 type-body">{c.description}</p>}
      {is_mine && (
        <label className="mt-4 flex items-center justify-between gap-3 border-y border-hairline py-3 type-body">
          <span className="flex items-center gap-2">
            {c.is_private && <Lock size={16} className="text-muted" aria-hidden />}
            Show on my profile
          </span>
          <input
            type="checkbox"
            checked={!c.is_private}
            onChange={(e) =>
              update.mutate(
                { is_private: !e.target.checked },
                {
                  onSuccess: (r) =>
                    toast(r.is_private ? 'Collection is private' : 'Collection is on your profile'),
                },
              )
            }
            className="size-5 accent-gold"
          />
        </label>
      )}
      {items.length === 0 ? (
        <EmptyState>Save a paper, then add it here from its page.</EmptyState>
      ) : (
        items.map((s) => (
          <div key={s.save_id} className="border-b border-hairline">
            <div className="[&>div]:border-b-0">
              <PaperCard paper={s.paper} />
            </div>
            {is_mine && (
              <div className="-mt-2 flex items-start justify-between gap-2 pb-2">
                <NoteEditor saveId={s.save_id} note={s.note} />
                <button
                  type="button"
                  className="h-11 shrink-0 px-2 type-meta text-muted"
                  onClick={() => unfile.mutate({ paperId: s.paper.id, collectionId: c.id })}
                >
                  Remove
                </button>
              </div>
            )}
          </div>
        ))
      )}
    </>
  )
}

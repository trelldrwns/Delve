import { Lock } from 'lucide-react'
import { useState } from 'react'
import { useToast } from '../../components/Toast'
import { useEditNote } from './hooks'

/** A private note on one save. Only its owner ever sees it (never other members, search or the LLM). */
export function NoteEditor({ saveId, note }: { saveId: string; note: string | null }) {
  const [draft, setDraft] = useState(note ?? '')
  const [editing, setEditing] = useState(false)
  const edit = useEditNote()
  const toast = useToast()
  if (!editing)
    return (
      <button
        type="button"
        onClick={() => setEditing(true)}
        className="flex min-h-11 w-full items-start gap-1.5 py-2 text-left type-meta text-muted"
      >
        <Lock size={13} className="mt-0.5 shrink-0" aria-hidden />
        {note ? <span className="text-text">{note}</span> : 'Add a private note'}
      </button>
    )
  return (
    <form
      className="space-y-2 py-2"
      onSubmit={(e) => {
        e.preventDefault()
        edit.mutate(
          { saveId, note: draft },
          { onSuccess: () => setEditing(false), onError: (err) => toast(err.message) },
        )
      }}
    >
      <textarea
        autoFocus
        value={draft}
        maxLength={5000}
        rows={3}
        aria-label="Private note"
        onChange={(e) => setDraft(e.target.value)}
        className="w-full resize-none rounded-xl bg-surface-2 px-3 py-2 text-[16px] lg:text-[14px]"
      />
      <div className="flex justify-end gap-2">
        <button
          type="button"
          onClick={() => setEditing(false)}
          className="h-9 px-3 type-meta text-muted"
        >
          Cancel
        </button>
        <button
          type="submit"
          className="h-9 rounded-lg border border-hairline px-3 type-meta font-medium"
        >
          {edit.isPending ? 'Saving…' : 'Save note'}
        </button>
      </div>
      <p className="type-meta text-faint">Only you can see this note.</p>
    </form>
  )
}

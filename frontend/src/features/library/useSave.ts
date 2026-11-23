import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import { useToast } from '../../components/Toast'
import { patchCached } from '../../lib/cache'

const isPaper = (id: string) => (o: Record<string, unknown>) => o.id === id && 'save_count' in o

/** Optimistic save / unsave of a paper: flips every cached card, rolls back with a toast. */
export function useToggleSave() {
  const qc = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async ({ id, saved }: { id: string; saved: boolean }) =>
      saved
        ? must(api.POST('/api/library/saves', { body: { paper_id: id } }))
        : must(
            api.DELETE('/api/library/papers/{paper_id}', { params: { path: { paper_id: id } } }),
          ),
    onMutate: ({ id, saved }) =>
      patchCached(qc, isPaper(id), (o) => ({
        saved,
        save_count: Math.max(0, (o.save_count as number) + (saved ? 1 : -1)),
      })),
    onError: (_e, { id, saved }) => {
      patchCached(qc, isPaper(id), (o) => ({
        saved: !saved,
        save_count: Math.max(0, (o.save_count as number) + (saved ? -1 : 1)),
      }))
      toast(saved ? 'Couldn’t save. Try again.' : 'Couldn’t remove. Try again.')
    },
    onSuccess: (_d, { saved }) => {
      toast(saved ? 'Saved to your library' : 'Removed from your library')
      qc.invalidateQueries({ queryKey: ['saves'] })
      qc.invalidateQueries({ queryKey: ['chanakya'] })
      qc.invalidateQueries({ queryKey: ['collections'] })
      qc.invalidateQueries({ queryKey: ['paper'] })
    },
  })
}

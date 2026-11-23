import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import { useToast } from '../../components/Toast'
import { patchCached } from '../../lib/cache'

type Target = 'post' | 'comment'
const isVotable = (id: string) => (o: Record<string, unknown>) => o.id === id && 'upvote_count' in o

/** Optimistic upvote toggle on a post or comment; rolls back everywhere with a toast. */
export function useVote() {
  const qc = useQueryClient()
  const toast = useToast()
  const flip = (id: string, voted: boolean) =>
    patchCached(qc, isVotable(id), (o) => ({
      voted,
      upvote_count: Math.max(0, (o.upvote_count as number) + (voted ? 1 : -1)),
    }))
  return useMutation({
    mutationFn: ({ target, id, voted }: { target: Target; id: string; voted: boolean }) => {
      const params = { path: { target, target_id: id } }
      return must(
        voted
          ? api.PUT('/api/votes/{target}/{target_id}', { params })
          : api.DELETE('/api/votes/{target}/{target_id}', { params }),
      )
    },
    onMutate: ({ id, voted }) => flip(id, voted),
    onError: (_e, { id, voted }) => {
      flip(id, !voted)
      toast('Couldn’t update your vote. Try again.')
    },
    onSuccess: (r, { id }) =>
      patchCached(qc, isVotable(id), () => ({ voted: r.voted, upvote_count: r.count })),
  })
}

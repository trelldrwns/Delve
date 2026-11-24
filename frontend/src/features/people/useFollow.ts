import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import { useToast } from '../../components/Toast'

/** Follow / unfollow a member (by handle) or a topic (by slug). */
export function useFollow(kind: 'user' | 'topic') {
  const qc = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: async ({ key, follow }: { key: string; follow: boolean }): Promise<void> => {
      if (kind === 'user') {
        const params = { path: { handle: key } }
        await must(
          follow
            ? api.POST('/api/users/{handle}/follow', { params })
            : api.DELETE('/api/users/{handle}/follow', { params }),
        )
        return
      }
      const params = { path: { slug: key } }
      await must(
        follow
          ? api.POST('/api/topics/{slug}/follow', { params })
          : api.DELETE('/api/topics/{slug}/follow', { params }),
      )
    },
    onError: () => toast('Couldn’t update. Try again.'),
    onSettled: () => {
      for (const k of ['profile', 'topic', 'topics', 'feed', 'people', 'suggestions', 'recs'])
        qc.invalidateQueries({ queryKey: [k] })
    },
  })
}

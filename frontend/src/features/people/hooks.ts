import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import type { components } from '../../api/schema'
import { nextCursor } from '../../components/InfiniteList'
import { meKey } from '../auth/useAuth'

export function useProfile(handle: string) {
  return useQuery({
    queryKey: ['profile', handle],
    queryFn: () => must(api.GET('/api/users/{handle}', { params: { path: { handle } } })),
  })
}

export function useUserPosts(handle: string) {
  return useInfiniteQuery({
    queryKey: ['user-posts', handle],
    queryFn: ({ pageParam }) =>
      must(
        api.GET('/api/users/{handle}/posts', {
          params: { path: { handle }, query: { cursor: pageParam } },
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

export function useUserReplies(handle: string) {
  return useInfiniteQuery({
    queryKey: ['user-replies', handle],
    queryFn: ({ pageParam }) =>
      must(
        api.GET('/api/users/{handle}/replies', {
          params: { path: { handle }, query: { cursor: pageParam } },
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

export function useUserCollections(handle: string) {
  return useQuery({
    queryKey: ['profile-collections', handle],
    queryFn: () =>
      must(api.GET('/api/users/{handle}/collections', { params: { path: { handle } } })),
  })
}

export function useUpdateProfile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: components['schemas']['ProfileIn']) =>
      must(api.PATCH('/api/users/me', { body })),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['profile'] })
      qc.invalidateQueries({ queryKey: meKey })
    },
  })
}

export function useSuggestions(topicIds: string[], enabled = true) {
  return useQuery({
    queryKey: ['suggestions', topicIds],
    queryFn: () =>
      must(api.GET('/api/onboarding/suggestions', { params: { query: { topic_ids: topicIds } } })),
    enabled,
  })
}

export function useOnboard() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: components['schemas']['OnboardingIn']) =>
      must(api.POST('/api/onboarding', { body })),
    onSuccess: () => qc.invalidateQueries(),
  })
}

export function useRecPeople(limit = 5) {
  return useQuery({
    queryKey: ['recs', 'people', limit],
    queryFn: () => must(api.GET('/api/recs/people', { params: { query: { limit } } })),
    staleTime: 5 * 60_000,
  })
}

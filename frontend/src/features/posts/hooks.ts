import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import type { components, operations } from '../../api/schema'
import { nextCursor } from '../../components/InfiniteList'
import { usePrefetch } from '../../lib/prefetch'

export type CommonsParams = NonNullable<
  operations['commons_api_commons_get']['parameters']['query']
>

export function useFeed(tab: 'foryou' | 'following') {
  return useInfiniteQuery({
    queryKey: ['feed', tab],
    queryFn: ({ pageParam }) =>
      must(api.GET('/api/feed', { params: { query: { tab, cursor: pageParam } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

export function useCommons(params: Omit<CommonsParams, 'cursor'>) {
  return useInfiniteQuery({
    queryKey: ['commons', params],
    queryFn: ({ pageParam }) =>
      must(api.GET('/api/commons', { params: { query: { ...params, cursor: pageParam } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

const postQuery = (id: string) => ({
  queryKey: ['post', id],
  queryFn: () => must(api.GET('/api/posts/{post_id}', { params: { path: { post_id: id } } })),
})

export const usePost = (id: string) => useQuery(postQuery(id))

/** `{...prefetchPost(id)}` on an element that opens /post/:id */
export function usePrefetchPost() {
  const prefetch = usePrefetch(() => import('./PostPage'))
  return (id: string) => prefetch(postQuery(id))
}

const refreshLists = (qc: ReturnType<typeof useQueryClient>) => {
  for (const k of ['feed', 'commons', 'user-posts', 'topic-posts'])
    qc.invalidateQueries({ queryKey: [k] })
}

export function useCreatePost() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: components['schemas']['PostIn']) => must(api.POST('/api/posts', { body })),
    onSuccess: () => refreshLists(qc),
  })
}

export function useDeletePost() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      must(api.DELETE('/api/posts/{post_id}', { params: { path: { post_id: id } } })),
    onSuccess: () => refreshLists(qc),
  })
}

export function useComment(postId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { body: string; parent_id?: string | null }) =>
      must(
        api.POST('/api/posts/{post_id}/comments', { params: { path: { post_id: postId } }, body }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['post', postId] })
      refreshLists(qc)
    },
  })
}

export function useDeleteComment(postId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) =>
      must(api.DELETE('/api/comments/{comment_id}', { params: { path: { comment_id: id } } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['post', postId] }),
  })
}

export function useResolve(postId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (commentId: string | null) =>
      must(
        api.POST('/api/posts/{post_id}/resolve', {
          params: { path: { post_id: postId } },
          body: { comment_id: commentId },
        }),
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['post', postId] })
      refreshLists(qc)
    },
  })
}

export function useTopics() {
  return useQuery({
    queryKey: ['topics'],
    queryFn: () => must(api.GET('/api/topics')),
    staleTime: 5 * 60_000,
  })
}

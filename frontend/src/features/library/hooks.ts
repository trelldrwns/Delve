import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import type { components, operations } from '../../api/schema'
import { nextCursor } from '../../components/InfiniteList'

export type ChanakyaParams = NonNullable<
  operations['chanakya_library_api_library_chanakya_get']['parameters']['query']
>

export function useSaves() {
  return useInfiniteQuery({
    queryKey: ['saves'],
    queryFn: ({ pageParam }) =>
      must(api.GET('/api/library/saves', { params: { query: { cursor: pageParam } } })),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

export function useChanakya(params: Omit<ChanakyaParams, 'cursor'>) {
  return useInfiniteQuery({
    queryKey: ['chanakya', params],
    queryFn: ({ pageParam }) =>
      must(
        api.GET('/api/library/chanakya', { params: { query: { ...params, cursor: pageParam } } }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: nextCursor,
  })
}

export function useCollections() {
  return useQuery({
    queryKey: ['collections'],
    queryFn: () => must(api.GET('/api/library/collections')),
  })
}

export function useCollection(id: string) {
  return useQuery({
    queryKey: ['collections', id],
    queryFn: () =>
      must(api.GET('/api/library/collections/{cid}', { params: { path: { cid: id } } })),
  })
}

function useInvalidateLibrary() {
  const qc = useQueryClient()
  return () => {
    for (const k of ['saves', 'collections', 'chanakya', 'paper', 'profile-collections'])
      qc.invalidateQueries({ queryKey: [k] })
  }
}

export function useCreateCollection() {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: (body: components['schemas']['CollectionIn']) =>
      must(api.POST('/api/library/collections', { body })),
    onSuccess: done,
  })
}

export function useUpdateCollection(id: string) {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: (body: components['schemas']['CollectionPatch']) =>
      must(api.PATCH('/api/library/collections/{cid}', { params: { path: { cid: id } }, body })),
    onSuccess: done,
  })
}

export function useDeleteCollection() {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: (id: string) =>
      must(api.DELETE('/api/library/collections/{cid}', { params: { path: { cid: id } } })),
    onSuccess: done,
  })
}

/** Save a paper, optionally into a collection and/or with a note. */
export function useFile() {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: (body: components['schemas']['SaveIn']) =>
      must(api.POST('/api/library/saves', { body })),
    onSuccess: done,
  })
}

export function useUnfile() {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: ({ paperId, collectionId }: { paperId: string; collectionId?: string }) =>
      must(
        api.DELETE('/api/library/papers/{paper_id}', {
          params: { path: { paper_id: paperId }, query: { collection_id: collectionId } },
        }),
      ),
    onSuccess: done,
  })
}

export function useEditNote() {
  const done = useInvalidateLibrary()
  return useMutation({
    mutationFn: ({ saveId, note }: { saveId: string; note: string }) =>
      must(
        api.PATCH('/api/library/saves/{save_id}', {
          params: { path: { save_id: saveId } },
          body: { note },
        }),
      ),
    onSuccess: done,
  })
}

export function useResolve() {
  return useMutation({
    mutationFn: (input: string) => must(api.POST('/api/library/resolve', { body: { input } })),
  })
}

/** "For you" papers (F6) with their reasons. Not refetched on save, so a card saved from the
 * rail stays put (shown as saved) instead of vanishing under the finger. */
export function useRecPapers(limit = 10) {
  return useQuery({
    queryKey: ['recs', 'papers', limit],
    queryFn: () => must(api.GET('/api/recs/papers', { params: { query: { limit } } })),
    staleTime: 5 * 60_000,
  })
}

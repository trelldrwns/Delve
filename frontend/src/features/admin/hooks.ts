import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, must } from '../../api/client'
import type { components } from '../../api/schema'

export type S = components['schemas']

// gold is rebuilt nightly, so a minute of staleness costs nothing
const opts = { staleTime: 60_000, placeholderData: keepPreviousData }

export const useOverview = () =>
  useQuery({
    queryKey: ['admin', 'overview'],
    queryFn: () => must(api.GET('/api/admin/overview')),
    ...opts,
  })

export type Drill = { school?: string; topic?: string; member?: string }

export const useDrilldown = (q: Drill) =>
  useQuery({
    queryKey: ['admin', 'drilldown', q],
    queryFn: () => must(api.GET('/api/admin/drilldown', { params: { query: q } })),
    ...opts,
  })

export const useTopicsAdmin = (school?: string) =>
  useQuery({
    queryKey: ['admin', 'topics', school ?? null],
    queryFn: () => must(api.GET('/api/admin/topics', { params: { query: { school } } })),
    ...opts,
  })

export type Kind = 'reply' | 'upvote' | 'follow' | 'co_save'

export const useCollaboration = (kind?: Kind) =>
  useQuery({
    queryKey: ['admin', 'collaboration', kind ?? null],
    queryFn: () => must(api.GET('/api/admin/collaboration', { params: { query: { kind } } })),
    ...opts,
  })

export const useLibraryAdmin = () =>
  useQuery({
    queryKey: ['admin', 'library'],
    queryFn: () => must(api.GET('/api/admin/library')),
    ...opts,
  })

export const useTrendsAdmin = () =>
  useQuery({
    queryKey: ['admin', 'trends'],
    queryFn: () => must(api.GET('/api/admin/trends')),
    ...opts,
  })

export type AlertMethod = 'zscore' | 'ewma'

export const useAlerts = (method: AlertMethod) =>
  useQuery({
    queryKey: ['admin', 'alerts', method],
    queryFn: () =>
      must(api.GET('/api/admin/alerts', { params: { query: { method, limit: 300 } } })),
    ...opts,
  })

export function useReviewAlert() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: S['AlertAction']['status'] }) =>
      must(
        api.POST('/api/admin/alerts/{alert_id}', {
          params: { path: { alert_id: id } },
          body: { status },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin', 'alerts'] }),
  })
}

export type FlagStatus = 'open' | 'confirmed' | 'dismissed'

export const useFlags = (status: FlagStatus) =>
  useQuery({
    queryKey: ['admin', 'flags', status],
    queryFn: () => must(api.GET('/api/admin/flags', { params: { query: { status, limit: 500 } } })),
    ...opts,
  })

export function useReviewFlags() {
  const qc = useQueryClient()
  return useMutation({
    // one member's flags (account + content) decided together
    mutationFn: async ({ ids, action }: { ids: string[]; action: 'confirm' | 'dismiss' }) => {
      for (const id of ids)
        await must(
          api.POST('/api/admin/flags/{flag_id}', {
            params: { path: { flag_id: id } },
            body: { action },
          }),
        )
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ['admin', 'flags'] }),
  })
}

export const usePipeline = () =>
  useQuery({
    queryKey: ['admin', 'pipeline'],
    queryFn: () => must(api.GET('/api/admin/pipeline')),
    ...opts,
  })

export const useEvaluation = () =>
  useQuery({
    queryKey: ['admin', 'evaluation'],
    queryFn: () => must(api.GET('/api/admin/evaluation')),
    ...opts,
  })

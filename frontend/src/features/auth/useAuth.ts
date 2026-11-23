import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, errorMessage, type User } from '../../api/client'
import type { components } from '../../api/schema'

export const meKey = ['me'] as const

/** The signed-in user, or null when signed out. */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async (): Promise<User | null> => {
      let { data, response } = await api.GET('/api/auth/me')
      if (response.status === 401) {
        // access cookie expired: try the refresh cookie once
        const r = await api.POST('/api/auth/refresh')
        if (!r.data) return null
        ;({ data, response } = await api.GET('/api/auth/me'))
      }
      if (!data) throw new Error(`me failed: ${response.status}`)
      return data
    },
    staleTime: 5 * 60_000,
    retry: false,
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: components['schemas']['LoginIn']) => {
      const { data, error } = await api.POST('/api/auth/login', { body })
      if (!data) throw new Error(errorMessage(error))
      return data
    },
    onSuccess: (user) => qc.setQueryData(meKey, user),
  })
}

export function useRegister() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: components['schemas']['RegisterIn']) => {
      const { data, error } = await api.POST('/api/auth/register', { body })
      if (!data) throw new Error(errorMessage(error))
      return data
    },
    onSuccess: (user) => qc.setQueryData(meKey, user),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.POST('/api/auth/logout'),
    onSettled: () => {
      qc.clear()
      qc.setQueryData(meKey, null)
    },
  })
}

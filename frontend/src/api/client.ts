import createClient, { type Middleware } from 'openapi-fetch'
import type { components, paths } from './schema'

export type User = components['schemas']['UserOut']

/** The API's error shape: {error: {code, message}}. */
export function errorMessage(
  error: unknown,
  fallback = 'Something went wrong. Try again.',
): string {
  const msg = (error as { error?: { message?: unknown } } | undefined)?.error?.message
  return typeof msg === 'string' ? msg : fallback
}

// One shared refresh at a time; concurrent 401s wait on the same promise.
let refreshing: Promise<boolean> | null = null
function refreshSession(): Promise<boolean> {
  refreshing ??= fetch('/api/auth/refresh', { method: 'POST', credentials: 'include' })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

const pending = new WeakMap<Request, Request>()

/** On a 401 outside /api/auth, refresh the access cookie once and retry the request. */
const refreshOn401: Middleware = {
  onRequest({ request }) {
    if (!request.url.includes('/api/auth/')) pending.set(request, request.clone())
    return request
  },
  async onResponse({ request, response }) {
    const retry = pending.get(request)
    pending.delete(request)
    if (response.status !== 401 || !retry) return response
    return (await refreshSession()) ? fetch(retry) : response
  },
}

export const api = createClient<paths>({ baseUrl: '', credentials: 'include' })
api.use(refreshOn401)

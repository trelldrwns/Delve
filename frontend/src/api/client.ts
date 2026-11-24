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
export function refreshSession(): Promise<boolean> {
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

/** One id per browser tab session, sent with every call so `events.session_id` groups a visit. */
export function sessionId(): string {
  try {
    let id = sessionStorage.getItem('delve-session')
    if (!id) {
      // randomUUID needs a secure context; phone testing over plain LAN http has none
      id =
        crypto.randomUUID?.() ?? `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`
      sessionStorage.setItem('delve-session', id)
    }
    return id
  } catch {
    return 'no-storage'
  }
}

const session: Middleware = {
  onRequest({ request }) {
    request.headers.set('x-delve-session', sessionId())
    return request
  },
}

export const api = createClient<paths>({ baseUrl: '', credentials: 'include' })
api.use(session, refreshOn401)

/** Unwrap an openapi-fetch result: the data, or throw with the API's error message. */
export async function must<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call
  if (response.ok) return data as T
  throw new Error(errorMessage(error))
}

import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { Wordmark } from '../../components/Header'
import { Button } from '../../components/Field'
import { useMe } from './useAuth'

/** Gate for the app: signed-out visitors go to /signin and come back afterwards. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const me = useMe()
  const location = useLocation()

  if (me.isPending) {
    return (
      <div className="grid min-h-dvh place-items-center" aria-busy>
        <Wordmark size="text-[32px]" />
      </div>
    )
  }
  if (me.isError) {
    return (
      <div className="grid min-h-dvh place-items-center px-4 text-center">
        <div>
          <p className="type-body text-muted">Can’t reach Delve right now.</p>
          <Button className="mt-4" onClick={() => me.refetch()}>
            Try again
          </Button>
        </div>
      </div>
    )
  }
  if (!me.data) return <Navigate to="/signin" replace state={{ from: location.pathname }} />
  if (!me.data.onboarded_at && location.pathname !== '/onboarding')
    return <Navigate to="/onboarding" replace />
  return children
}

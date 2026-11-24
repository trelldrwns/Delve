// App-level screens without a feature folder: settings, 404 and the route error boundary.
import { Link, useNavigate, useRouteError } from 'react-router'
import { Button } from '../components/Field'
import { useLogout, useMe } from '../features/auth/useAuth'
import { EmptyState } from '../components/EmptyState'
import { SegmentedControl } from '../components/SegmentedControl'
import { useTheme, type ThemePref } from '../design/theme'
import { useInstall } from '../lib/pwa'

function Title({ children }: { children: string }) {
  return <h1 className="pb-2 pt-4 type-title">{children}</h1>
}

const THEMES = [
  { value: 'system', label: 'System' },
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
] as const

export function SettingsPage() {
  const { pref, setPref } = useTheme()
  const { data: me } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const install = useInstall()
  return (
    <>
      <Title>Settings</Title>
      {me && (
        <div className="flex items-center justify-between border-b border-hairline py-4">
          <div className="min-w-0">
            <p className="truncate type-body font-medium">{me.name}</p>
            <p className="truncate type-meta text-muted">
              @{me.handle} · {me.role}
            </p>
          </div>
          <Button
            variant="secondary"
            loading={logout.isPending}
            onClick={() =>
              logout.mutate(undefined, { onSettled: () => navigate('/signin', { replace: true }) })
            }
          >
            Sign out
          </Button>
        </div>
      )}
      {me?.role === 'admin' && (
        <Link
          to="/admin"
          className="flex items-center justify-between border-b border-hairline py-4 type-body"
        >
          Admin dashboard
          <span className="type-meta text-muted">Analytics, moderation, pipeline</span>
        </Link>
      )}
      <div className="flex items-center justify-between border-b border-hairline py-4">
        <span className="type-body">Theme</span>
        <SegmentedControl<ThemePref>
          label="Theme"
          value={pref}
          options={THEMES}
          onChange={setPref}
        />
      </div>
      {install && (
        <div className="flex items-center justify-between border-b border-hairline py-4">
          <span className="type-body">Install Delve on this device</span>
          <Button variant="secondary" onClick={() => void install()}>
            Install
          </Button>
        </div>
      )}
    </>
  )
}

const goHome = (
  <Link
    to="/"
    className="inline-grid h-11 place-items-center rounded-xl bg-gold px-5 type-meta font-semibold text-on-gold"
  >
    Go home
  </Link>
)

export function NotFoundPage() {
  return <EmptyState action={goHome}>This page doesn’t exist.</EmptyState>
}

export function RouteError() {
  const err = useRouteError()
  console.error(err)
  return (
    <main className="mx-auto max-w-[680px] px-4">
      <EmptyState action={goHome}>Something went wrong loading this page.</EmptyState>
    </main>
  )
}

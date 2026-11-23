// Phase 0 placeholder screens. Each moves into its own features/* folder when its phase builds it.
import { Link, useNavigate, useRouteError } from 'react-router'
import { Button } from '../components/Field'
import { useLogout, useMe } from '../features/auth/useAuth'
import { EmptyState, PostSkeleton } from '../components/EmptyState'
import { SegmentedControl } from '../components/SegmentedControl'
import { useTheme, type ThemePref } from '../design/theme'

function Title({ children }: { children: string }) {
  return <h1 className="pb-2 pt-4 type-title">{children}</h1>
}

export function HomePage() {
  return (
    <>
      <Title>Home</Title>
      <p className="type-meta text-muted">
        The feed arrives in phase 4. Scroll to see the dock hide.
      </p>
      {Array.from({ length: 14 }, (_, i) => (
        <PostSkeleton key={i} />
      ))}
    </>
  )
}

export function CommonsPage() {
  return (
    <>
      <Title>Commons</Title>
      <EmptyState>The forum arrives in phase 4.</EmptyState>
    </>
  )
}

export function LibraryPage() {
  return (
    <>
      <Title>Library</Title>
      <EmptyState>Save papers from search or paste a DOI.</EmptyState>
    </>
  )
}

export function NotificationsPage() {
  return (
    <>
      <Title>Notifications</Title>
      <EmptyState>You’re all caught up.</EmptyState>
    </>
  )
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
      <div className="flex items-center justify-between border-b border-hairline py-4">
        <span className="type-body">Theme</span>
        <SegmentedControl<ThemePref>
          label="Theme"
          value={pref}
          options={THEMES}
          onChange={setPref}
        />
      </div>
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

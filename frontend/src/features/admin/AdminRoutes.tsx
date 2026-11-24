import {
  Activity,
  ArrowLeft,
  BookOpen,
  ClipboardCheck,
  Flame,
  LayoutDashboard,
  Network,
  ShieldAlert,
  Tags,
} from 'lucide-react'
import { NavLink, Navigate, Route, Routes } from 'react-router'
import { Wordmark } from '../../components/Header'
import { useMe } from '../auth/useAuth'
import { CollaborationPage } from './CollaborationPage'
import { EvaluationPage } from './EvaluationPage'
import { LibraryAdminPage } from './LibraryAdminPage'
import { ModerationPage } from './ModerationPage'
import { OverviewPage } from './OverviewPage'
import { PipelinePage } from './PipelinePage'
import { TopicsAdminPage } from './TopicsAdminPage'
import { TrendsPage } from './TrendsPage'

const PAGES = [
  { to: '', label: 'Overview', icon: LayoutDashboard, el: <OverviewPage /> },
  { to: 'topics', label: 'Topics', icon: Tags, el: <TopicsAdminPage /> },
  { to: 'collaboration', label: 'Collaboration', icon: Network, el: <CollaborationPage /> },
  { to: 'library', label: 'Library', icon: BookOpen, el: <LibraryAdminPage /> },
  { to: 'trends', label: 'Trends & alerts', icon: Flame, el: <TrendsPage /> },
  { to: 'moderation', label: 'Moderation', icon: ShieldAlert, el: <ModerationPage /> },
  { to: 'pipeline', label: 'Pipeline health', icon: Activity, el: <PipelinePage /> },
  { to: 'evaluation', label: 'Evaluation', icon: ClipboardCheck, el: <EvaluationPage /> },
]

/** AdminShell (DESIGN.md §4): left sidebar on desktop, a scrolling tab row on smaller
 * screens, wide content, no dock. Loaded as its own chunk (Recharts lives only here). */
export default function AdminRoutes() {
  const { data: me } = useMe()
  if (me?.role !== 'admin') return <Navigate to="/" replace />
  return (
    <div className="min-h-dvh bg-bg lg:flex">
      <aside className="border-b border-hairline lg:sticky lg:top-0 lg:h-dvh lg:w-60 lg:shrink-0 lg:border-r lg:border-b-0">
        <div className="flex items-center justify-between gap-4 px-4 pt-4 lg:block lg:px-5 lg:pt-6">
          <NavLink to="/" className="flex items-center gap-2 type-meta text-muted hover:text-text">
            <ArrowLeft size={16} aria-hidden /> Back to Delve
          </NavLink>
          <p className="lg:mt-6">
            <Wordmark /> <span className="type-micro text-muted">Admin</span>
          </p>
        </div>
        <nav
          aria-label="Admin"
          className="flex gap-1 overflow-x-auto px-3 py-3 lg:mt-4 lg:flex-col lg:overflow-visible"
        >
          {PAGES.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to === '' ? '/admin' : `/admin/${to}`}
              end={to === ''}
              className={({ isActive }) =>
                `flex h-10 shrink-0 items-center gap-3 rounded-xl px-3 type-meta font-medium ${
                  isActive ? 'bg-surface-2 text-text' : 'text-muted hover:text-text'
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon size={18} strokeWidth={isActive ? 2.25 : 1.75} aria-hidden />
                  {label}
                </>
              )}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 md:px-6 lg:px-8 lg:py-8">
        <div className="mx-auto max-w-[1200px]">
          <Routes>
            {PAGES.map((p) => (
              <Route key={p.to} index={p.to === ''} path={p.to || undefined} element={p.el} />
            ))}
            <Route path="*" element={<Navigate to="/admin" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  )
}

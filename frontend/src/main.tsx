import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import './index.css'

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, RouterProvider } from 'react-router'
import { AppShell } from './app/AppShell'
import { NotFoundPage, RouteError, SettingsPage } from './app/pages'
import { ToastProvider } from './components/Toast'
import { CollectionPage } from './features/library/CollectionPage'
import { LibraryPage } from './features/library/LibraryPage'
import { NotificationsPage } from './features/notifications/NotificationsPage'
import { PaperPage } from './features/papers/PaperPage'
import { OnboardingPage } from './features/people/OnboardingPage'
import { ProfilePage } from './features/people/ProfilePage'
import { CommonsPage } from './features/posts/CommonsPage'
import { HomePage } from './features/posts/HomePage'
import { PostPage } from './features/posts/PostPage'
import { TopicPage } from './features/topics/TopicPage'
import { ThemeProvider } from './design/theme'
import { SignInPage, SignUpPage } from './features/auth/AuthPages'
import { RequireAuth } from './features/auth/RequireAuth'

// admin is its own chunk: Recharts and the dashboard never load for members
const AdminRoutes = lazy(() => import('./features/admin/AdminRoutes'))

const router = createBrowserRouter([
  { path: '/signin', element: <SignInPage />, errorElement: <RouteError /> },
  { path: '/signup', element: <SignUpPage />, errorElement: <RouteError /> },
  {
    path: '/onboarding',
    element: (
      <RequireAuth>
        <OnboardingPage />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
  },
  {
    path: '/admin/*',
    element: (
      <RequireAuth>
        <Suspense fallback={<div className="min-h-dvh bg-bg" aria-busy />}>
          <AdminRoutes />
        </Suspense>
      </RequireAuth>
    ),
    errorElement: <RouteError />,
  },
  {
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'commons', element: <CommonsPage /> },
      { path: 'library', element: <LibraryPage /> },
      { path: 'library/c/:id', element: <CollectionPage /> },
      { path: 'post/:id', element: <PostPage /> },
      { path: 'paper/:id', element: <PaperPage /> },
      { path: 'u/:handle', element: <ProfilePage /> },
      { path: 'topic/:slug', element: <TopicPage /> },
      { path: 'notifications', element: <NotificationsPage /> },
      { path: 'settings', element: <SettingsPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, refetchOnWindowFocus: false } },
})

const rootEl = document.getElementById('root')
if (!rootEl) throw new Error('#root missing from index.html')

createRoot(rootEl).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <ThemeProvider>
          {/* reducedMotion="user": transforms/layout become instant, opacity fades remain */}
          <MotionConfig reducedMotion="user">
            <RouterProvider router={router} />
          </MotionConfig>
        </ThemeProvider>
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
)

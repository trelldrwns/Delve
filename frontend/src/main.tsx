import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import './index.css'
import './lib/pwa' // attaches the install-prompt listener before first paint

import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MotionConfig } from 'motion/react'
import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Outlet, RouterProvider } from 'react-router'
import { AppShell } from './app/AppShell'
import { NotFoundPage, RouteError, SettingsPage } from './app/pages'
import { ToastProvider } from './components/Toast'
import { HomePage } from './features/posts/HomePage'
import { ThemeProvider } from './design/theme'
import { SignInPage, SignUpPage } from './features/auth/AuthPages'
import { RequireAuth } from './features/auth/RequireAuth'

// admin is its own chunk: Recharts and the dashboard never load for members
const AdminRoutes = lazy(() => import('./features/admin/AdminRoutes'))
const Blank = () => <div className="min-h-dvh bg-bg" aria-busy />

const router = createBrowserRouter([
  { path: '/signin', element: <SignInPage />, errorElement: <RouteError /> },
  { path: '/signup', element: <SignUpPage />, errorElement: <RouteError /> },
  {
    path: '/onboarding',
    element: (
      <RequireAuth>
        <Outlet />
      </RequireAuth>
    ),
    errorElement: <RouteError />,
    hydrateFallbackElement: <Blank />,
    children: [
      {
        index: true,
        lazy: () =>
          import('./features/people/OnboardingPage').then((m) => ({ Component: m.OnboardingPage })),
      },
    ],
  },
  {
    path: '/admin/*',
    element: (
      <RequireAuth>
        <Suspense fallback={<Blank />}>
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
    // shown only while a lazy page's chunk loads on a cold start (precached after first visit)
    hydrateFallbackElement: <Blank />,
    children: [
      { index: true, element: <HomePage /> },
      {
        path: 'commons',
        lazy: () =>
          import('./features/posts/CommonsPage').then((m) => ({ Component: m.CommonsPage })),
      },
      {
        path: 'library',
        lazy: () =>
          import('./features/library/LibraryPage').then((m) => ({ Component: m.LibraryPage })),
      },
      {
        path: 'library/c/:id',
        lazy: () =>
          import('./features/library/CollectionPage').then((m) => ({
            Component: m.CollectionPage,
          })),
      },
      {
        path: 'post/:id',
        lazy: () => import('./features/posts/PostPage').then((m) => ({ Component: m.PostPage })),
      },
      {
        path: 'paper/:id',
        lazy: () => import('./features/papers/PaperPage').then((m) => ({ Component: m.PaperPage })),
      },
      {
        path: 'u/:handle',
        lazy: () =>
          import('./features/people/ProfilePage').then((m) => ({ Component: m.ProfilePage })),
      },
      {
        path: 'topic/:slug',
        lazy: () => import('./features/topics/TopicPage').then((m) => ({ Component: m.TopicPage })),
      },
      {
        path: 'notifications',
        lazy: () =>
          import('./features/notifications/NotificationsPage').then((m) => ({
            Component: m.NotificationsPage,
          })),
      },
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

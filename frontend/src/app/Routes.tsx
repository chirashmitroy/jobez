import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Loader2, WifiOff } from 'lucide-react'
import { SessionProvider, useSession } from './state/session'
import { ToastProvider } from './state/toast'
import AppShell from './ui/AppShell'
import { Button } from './ui/primitives'
import Login from './pages/Login'
import Consent from './pages/Consent'
import Onboarding from './pages/Onboarding'
import Pricing, { BillingReturn } from './pages/Pricing'
import Feed from './pages/Feed'
import Discover from './pages/Discover'
import Applied from './pages/Applied'
import Posted from './pages/Posted'
import NewProject from './pages/NewProject'
import Applicants from './pages/Applicants'
import Chats from './pages/Chats'
import Profile from './pages/Profile'
import Notifications from './pages/Notifications'

/**
 * Routing.
 *
 * One gate component reads the session's own flags and sends the user to
 * whatever they still have to do. The order matters and is the backend's, not
 * ours: deletion → consent → name → phone → plan → the app. Every screen below
 * the gate can assume a usable account, which is why none of them re-check.
 */
function Gate({ children }: { children: React.ReactNode }) {
  const { gate, offline } = useSession()
  const location = useLocation()

  if (gate === 'loading') return <Splash />
  if (offline && gate === 'signed-out') return <Offline />

  if (gate === 'signed-out') return <Navigate to="/app/login" replace state={{ from: location }} />
  if (gate === 'deletion') return <DeletionPending />
  if (gate === 'consent') return <Navigate to="/app/consent" replace />
  if (gate === 'profile') return <Navigate to="/app/welcome" replace />
  if (gate === 'phone') return <Navigate to="/app/verify-phone" replace />
  if (gate === 'plan') return <Navigate to="/app/pricing" replace />

  return <AppShell>{children}</AppShell>
}

/** For the gate screens themselves: signed in, but not through the gate yet. */
function RequireSignedIn({
  children,
  allow,
}: {
  children: React.ReactNode
  allow: ReturnType<typeof useSession>['gate'][]
}) {
  const { gate } = useSession()
  if (gate === 'loading') return <Splash />
  if (gate === 'signed-out') return <Navigate to="/app/login" replace />
  // Already past this step — don't let someone sit on a gate they cleared.
  if (!allow.includes(gate)) return <Navigate to="/app" replace />
  return <>{children}</>
}

function Splash() {
  return (
    <div className="jz-app flex min-h-screen items-center justify-center bg-paper">
      <div className="flex flex-col items-center gap-4">
        <span className="font-display text-xl font-semibold tracking-tight text-ink">JOBEZ</span>
        <Loader2 size={18} className="animate-spin text-ink-soft" />
      </div>
    </div>
  )
}

function Offline() {
  return (
    <div className="jz-app flex min-h-screen items-center justify-center bg-paper px-6">
      <div className="max-w-md text-center">
        <span className="mx-auto mb-5 flex h-12 w-12 items-center justify-center bg-ink text-paper">
          <WifiOff size={20} />
        </span>
        <h1 className="font-display text-2xl font-semibold uppercase tracking-tight text-ink">
          Backend not reachable
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-ink-soft">
          The API should be running on <code className="font-mono">localhost:8000</code>. Start it from
          the <code className="font-mono">job-Ez</code> folder:
        </p>
        <pre className="mt-4 overflow-x-auto border border-line bg-white px-4 py-3 text-left font-mono text-xs text-ink">
          docker compose up -d{'\n'}
          docker compose exec web python manage.py seed_demo --with-cases
        </pre>
        <Button className="mt-6" onClick={() => window.location.reload()}>
          Try again
        </Button>
      </div>
    </div>
  )
}

function DeletionPending() {
  const { signOut } = useSession()
  return (
    <div className="jz-app flex min-h-screen items-center justify-center bg-paper px-6">
      <div className="max-w-md text-center">
        <h1 className="font-display text-2xl font-semibold uppercase tracking-tight text-ink">
          Account closing
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-ink-soft">
          This account is scheduled for deletion. During the grace period you can cancel the request
          from the privacy centre, or sign out and leave it to complete.
        </p>
        <Button variant="ghost" className="mt-6" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </div>
  )
}

/**
 * The payment provider returns to FRONTEND_ORIGIN + "/billing/return", which
 * is outside /app — so this wraps the return screen in the same providers the
 * rest of the app has, without nesting it under the /app route.
 */
export function BillingReturnRoute() {
  return (
    <ToastProvider>
      <SessionProvider>
        <BillingReturn />
      </SessionProvider>
    </ToastProvider>
  )
}

export default function AppRoutes() {
  return (
    <ToastProvider>
      <SessionProvider>
        <Routes>
          <Route path="login" element={<Login />} />
          <Route
            path="consent"
            element={
              <RequireSignedIn allow={['consent']}>
                <Consent />
              </RequireSignedIn>
            }
          />
          <Route
            path="welcome"
            element={
              <RequireSignedIn allow={['profile']}>
                <Onboarding step="profile" />
              </RequireSignedIn>
            }
          />
          <Route
            path="verify-phone"
            element={
              <RequireSignedIn allow={['phone']}>
                <Onboarding step="phone" />
              </RequireSignedIn>
            }
          />
          <Route path="pricing" element={<PricingRoute />} />
          <Route path="billing/return" element={<BillingReturn />} />

          <Route
            index
            element={
              <Gate>
                <Feed />
              </Gate>
            }
          />
          <Route
            path="project/:projectId"
            element={
              <Gate>
                <Feed />
              </Gate>
            }
          />
          <Route
            path="discover"
            element={
              <Gate>
                <Discover />
              </Gate>
            }
          />
          <Route
            path="applied"
            element={
              <Gate>
                <Applied />
              </Gate>
            }
          />
          <Route
            path="posted"
            element={
              <Gate>
                <Posted />
              </Gate>
            }
          />
          <Route
            path="posted/new"
            element={
              <Gate>
                <NewProject />
              </Gate>
            }
          />
          <Route
            path="posted/:projectId"
            element={
              <Gate>
                <Applicants />
              </Gate>
            }
          />
          <Route
            path="chats"
            element={
              <Gate>
                <Chats />
              </Gate>
            }
          />
          <Route
            path="chats/:conversationId"
            element={
              <Gate>
                <Chats />
              </Gate>
            }
          />
          <Route
            path="profile"
            element={
              <Gate>
                <Profile />
              </Gate>
            }
          />
          <Route
            path="profile/:userId"
            element={
              <Gate>
                <Profile />
              </Gate>
            }
          />
          <Route
            path="notifications"
            element={
              <Gate>
                <Notifications />
              </Gate>
            }
          />

          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </SessionProvider>
    </ToastProvider>
  )
}

/**
 * Pricing is both a gate (no plan yet) and an ordinary screen (changing plan),
 * so it renders bare in the first case and inside the shell in the second.
 */
function PricingRoute() {
  const { gate } = useSession()
  if (gate === 'loading') return <Splash />
  if (gate === 'signed-out') return <Navigate to="/app/login" replace />
  if (gate === 'consent') return <Navigate to="/app/consent" replace />
  if (gate === 'profile') return <Navigate to="/app/welcome" replace />
  if (gate === 'phone') return <Navigate to="/app/verify-phone" replace />

  if (gate === 'plan') {
    return (
      <div className="jz-app min-h-screen bg-paper">
        <Pricing />
      </div>
    )
  }
  return (
    <AppShell>
      <Pricing embedded />
    </AppShell>
  )
}

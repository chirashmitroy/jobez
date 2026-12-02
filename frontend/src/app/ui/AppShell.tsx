import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Bell,
  Briefcase,
  LayoutGrid,
  Layers,
  LogOut,
  Menu,
  MessageSquare,
  Send,
  User as UserIcon,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useSession } from '../state/session'
import { Avatar, Label, relativeDate } from './primitives'

const LINKS = [
  { to: '/app', label: 'Find work', icon: LayoutGrid, end: true },
  { to: '/app/discover', label: 'Discover', icon: Layers },
  { to: '/app/applied', label: 'Applied', icon: Send },
  { to: '/app/posted', label: 'Posted', icon: Briefcase },
  { to: '/app/chats', label: 'Chats', icon: MessageSquare, badge: 'chats' as const },
  { to: '/app/profile', label: 'Profile', icon: UserIcon },
]

export default function AppShell({ children }: { children: ReactNode }) {
  const { session, signOut, unreadCount, notifications, markNotificationsRead, unreadByConversation } =
    useSession()
  const [menuOpen, setMenuOpen] = useState(false)
  const [bellOpen, setBellOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const bellRef = useRef<HTMLDivElement>(null)

  const profile = session?.profile
  const fullName = [profile?.first_name, profile?.last_name].filter(Boolean).join(' ') || 'You'
  const chatUnread = Object.values(unreadByConversation).reduce((sum, n) => sum + n, 0)

  useEffect(() => {
    setMenuOpen(false)
    setBellOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!bellOpen) return
    const onClick = (event: MouseEvent) => {
      if (!bellRef.current?.contains(event.target as Node)) setBellOpen(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [bellOpen])

  const nav = (
    <nav className="flex flex-col gap-0.5">
      {LINKS.map((link) => {
        const count = link.badge === 'chats' ? chatUnread : 0
        return (
          <NavLink
            key={link.to}
            to={link.to}
            end={link.end}
            className={({ isActive }) =>
              cn(
                'group relative flex items-center justify-between gap-3 border-l-2 px-3 py-2.5 text-sm font-medium',
                'transition-[background-color,color,border-color] duration-200',
                isActive
                  ? 'border-ink bg-white text-ink'
                  : 'border-transparent text-ink-soft hover:border-line hover:bg-white/60 hover:text-ink'
              )
            }
          >
            <span className="flex items-center gap-3">
              <link.icon size={16} />
              {link.label}
            </span>
            {count > 0 && (
              <span className="rounded-full bg-student px-1.5 py-0.5 text-[10px] font-semibold text-white">
                {count}
              </span>
            )}
          </NavLink>
        )
      })}
    </nav>
  )

  const bell = (
    <div ref={bellRef} className="relative">
      <button
        onClick={() => {
          setBellOpen((open) => !open)
          if (!bellOpen) {
            const unread = notifications.filter((n) => !n.is_read).map((n) => n.id)
            if (unread.length) window.setTimeout(() => markNotificationsRead(unread), 1200)
          }
        }}
        aria-label={`Notifications${unreadCount ? `, ${unreadCount} unread` : ''}`}
        className="relative flex h-9 w-9 items-center justify-center border border-line bg-white text-ink transition-colors hover:border-ink"
      >
        <Bell size={16} />
        {unreadCount > 0 && (
          <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-student px-1 text-[9px] font-semibold text-white">
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>

      {bellOpen && (
        <div className="absolute right-0 top-11 z-50 w-[min(22rem,85vw)] border border-line bg-white shadow-xl">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <Label>Notifications</Label>
            <Link to="/app/notifications" className="text-[11px] text-ink-soft hover:text-ink">
              See all
            </Link>
          </div>
          <div className="max-h-[22rem] overflow-y-auto">
            {notifications.length === 0 ? (
              <p className="px-4 py-8 text-center text-sm text-ink-soft">Nothing yet.</p>
            ) : (
              notifications.slice(0, 8).map((note) => (
                <button
                  key={note.id}
                  onClick={() => {
                    setBellOpen(false)
                    navigate(routeForNotification(note.data))
                  }}
                  className={cn(
                    'flex w-full flex-col items-start gap-0.5 border-b border-line px-4 py-3 text-left transition-colors hover:bg-paper-dim',
                    !note.is_read && 'bg-student-dim/30'
                  )}
                >
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-ink">{note.title}</span>
                    <span className="shrink-0 text-[10px] text-ink-soft">
                      {relativeDate(note.created_at)}
                    </span>
                  </span>
                  <span className="line-clamp-2 text-xs text-ink-soft">{note.body}</span>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )

  return (
    <div className="jz-app min-h-screen bg-paper text-ink">
      {/* Mobile bar */}
      <header className="sticky top-0 z-40 flex items-center justify-between border-b border-line bg-paper/90 px-5 py-3 backdrop-blur-md lg:hidden">
        <Link to="/app" className="font-display text-base font-semibold tracking-tight">
          JOBEZ
        </Link>
        <div className="flex items-center gap-2">
          {bell}
          <button
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMenuOpen((open) => !open)}
            className="flex h-9 w-9 items-center justify-center border border-line bg-white"
          >
            {menuOpen ? <X size={16} /> : <Menu size={16} />}
          </button>
        </div>
      </header>

      {menuOpen && (
        <div className="border-b border-line bg-paper px-5 py-4 lg:hidden">
          {nav}
          <button
            onClick={() => {
              signOut()
              navigate('/app/login')
            }}
            className="mt-3 flex items-center gap-2 px-3 py-2 text-sm text-ink-soft"
          >
            <LogOut size={15} /> Sign out
          </button>
        </div>
      )}

      <div className="mx-auto flex max-w-[1500px] gap-10 px-5 py-6 lg:px-10 lg:py-9">
        <aside className="hidden w-60 shrink-0 lg:block">
          <div className="sticky top-9">
            <div className="mb-7 flex items-center justify-between">
              <Link to="/app" className="font-display text-lg font-semibold tracking-tight">
                JOBEZ
              </Link>
              {bell}
            </div>

            <Link
              to="/app/profile"
              className="mb-6 flex items-center gap-3 border border-line bg-white p-3 transition-colors hover:border-ink"
            >
              <Avatar name={fullName} url={profile?.avatar_url} />
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium text-ink">{fullName}</span>
                <span className="block truncate text-xs text-ink-soft">
                  {profile?.company_name || profile?.email}
                </span>
              </span>
            </Link>

            {nav}

            <button
              onClick={() => {
                signOut()
                navigate('/app/login')
              }}
              className="mt-6 flex items-center gap-2 px-3 py-2 text-sm text-ink-soft transition-colors hover:text-ink"
            >
              <LogOut size={15} /> Sign out
            </button>

            <Label className="mt-10">Demo</Label>
            <Link
              to="/"
              className="mt-2 block px-3 text-xs text-ink-soft underline-offset-4 hover:underline"
            >
              Back to landing page
            </Link>
          </div>
        </aside>

        <main className="min-w-0 flex-1 pb-16">{children}</main>
      </div>
    </div>
  )
}

/** Notifications carry the id of whatever they are about; route on that. */
export function routeForNotification(data: Record<string, number | string> | undefined) {
  if (!data) return '/app/notifications'
  if (data.conversation_id) return `/app/chats/${data.conversation_id}`
  if (data.application_id) return '/app/applied'
  if (data.project_id) return `/app/project/${data.project_id}`
  if (data.case_id) return '/app/notifications'
  return '/app/notifications'
}

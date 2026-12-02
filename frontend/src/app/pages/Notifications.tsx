import { useNavigate } from 'react-router-dom'
import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useSession } from '../state/session'
import { Button, Card, EmptyState, Label, PageTitle, relativeDate } from '../ui/primitives'
import { routeForNotification } from '../ui/AppShell'

const CATEGORY_TONE: Record<string, string> = {
  SECURITY: 'bg-red-50 text-red-700',
  BILLING: 'bg-business-dim text-business-ink',
  MARKETPLACE: 'bg-student-dim text-student',
  CHAT: 'bg-student-dim text-student',
  VERIFICATION: 'bg-paper-dim text-ink-soft',
  CASE: 'bg-red-50 text-red-700',
  PRIVACY: 'bg-paper-dim text-ink-soft',
  ANNOUNCEMENT: 'bg-paper-dim text-ink-soft',
}

/** The bell's full list. Notifications carry the id of whatever they're about. */
export default function Notifications() {
  const { notifications, markNotificationsRead, unreadCount } = useSession()
  const navigate = useNavigate()

  return (
    <>
      <PageTitle
        eyebrow="Notifications"
        title="What's happened"
        sub="Application updates, messages, billing and safety. New ones arrive live."
        actions={
          unreadCount > 0 ? (
            <Button
              variant="ghost"
              onClick={() =>
                markNotificationsRead(notifications.filter((n) => !n.is_read).map((n) => n.id))
              }
            >
              <Check size={15} /> Mark all read
            </Button>
          ) : undefined
        }
      />

      {notifications.length === 0 ? (
        <EmptyState title="Nothing yet" body="Updates about your projects and applications land here." />
      ) : (
        <div className="flex flex-col gap-2">
          {notifications.map((note, index) => (
            <Card
              key={note.id}
              interactive
              onClick={() => {
                if (!note.is_read) markNotificationsRead([note.id])
                navigate(routeForNotification(note.data))
              }}
              className={cn('flex items-start gap-4 p-4', !note.is_read && 'bg-student-dim/25')}
              style={{
                animation: `jz-rise 380ms cubic-bezier(0.22,1,0.36,1) ${Math.min(index, 10) * 35}ms both`,
              }}
            >
              <span
                className={cn(
                  'mt-0.5 shrink-0 rounded px-2 py-1 font-display text-[9px] font-semibold uppercase tracking-wide',
                  CATEGORY_TONE[note.category] ?? 'bg-paper-dim text-ink-soft'
                )}
              >
                {note.category.toLowerCase()}
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-start justify-between gap-3">
                  <span className="text-sm font-medium text-ink">{note.title}</span>
                  <span className="shrink-0 text-[10px] text-ink-soft">
                    {relativeDate(note.created_at)}
                  </span>
                </span>
                <span className="mt-0.5 block text-sm leading-relaxed text-ink-soft">{note.body}</span>
              </span>
              {!note.is_read && <span className="mt-2 h-2 w-2 shrink-0 rounded-full bg-student" />}
            </Card>
          ))}
        </div>
      )}

      <Label className="mt-10">Note</Label>
      <p className="mt-2 max-w-xl text-[11px] leading-relaxed text-ink-soft">
        This list holds what arrived while you've been signed in, plus the most recent page from the
        server.
      </p>
    </>
  )
}

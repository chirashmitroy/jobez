import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ApplicationStatus, SkillLevel } from '../api/types'

/* ---------------------------------------------------------------------------
   The product surface inherits the landing page's language: paper ground,
   hairline `line` borders, square corners, Space Grotesk for anything that
   behaves like a heading or a label, Inter for prose. Blue is the worker side,
   yellow the client side — the same two accents the landing page uses.

   Yellow is a surface colour only. It never carries text on light ground;
   `business-ink` exists for that.
--------------------------------------------------------------------------- */

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'blue' | 'yellow' | 'ghost' | 'quiet' | 'danger'
  size?: 'sm' | 'md' | 'lg'
  loading?: boolean
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', loading, className, children, disabled, ...props },
  ref
) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      {...props}
      className={cn(
        'group relative inline-flex items-center justify-center gap-2 rounded-md font-medium',
        'transition-[background-color,color,border-color,transform] duration-300 ease-out',
        'active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45',
        size === 'sm' && 'px-3.5 py-2 text-xs',
        size === 'md' && 'px-5 py-2.5 text-[13px]',
        size === 'lg' && 'px-7 py-3.5 text-sm',
        variant === 'primary' && 'bg-ink text-paper hover:bg-graphite',
        variant === 'blue' && 'bg-student text-white hover:bg-student-soft',
        variant === 'yellow' && 'bg-business text-ink hover:bg-business-soft',
        variant === 'ghost' && 'border border-line bg-white text-ink hover:border-ink hover:bg-paper-dim',
        variant === 'quiet' && 'text-ink-soft hover:bg-paper-dim hover:text-ink',
        variant === 'danger' && 'border border-red-300 bg-white text-red-700 hover:bg-red-50',
        className
      )}
    >
      {loading && <Loader2 size={14} className="animate-spin" />}
      {children}
    </button>
  )
})

export function Card({
  className,
  children,
  interactive,
  ...rest
}: {
  className?: string
  children: ReactNode
  interactive?: boolean
} & React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      {...rest}
      className={cn(
        'border border-line bg-white',
        interactive &&
          'cursor-pointer transition-[border-color,transform,box-shadow] duration-300 ease-out hover:-translate-y-0.5 hover:border-ink hover:shadow-[0_8px_24px_-12px_rgba(17,17,17,0.18)]',
        className
      )}
    >
      {children}
    </div>
  )
}

export function Label({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <span
      className={cn(
        'block font-display text-[10px] font-medium uppercase tracking-[0.16em] text-ink-soft',
        className
      )}
    >
      {children}
    </span>
  )
}

export function PageTitle({
  eyebrow,
  title,
  sub,
  actions,
}: {
  eyebrow?: string
  title: string
  sub?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <Label className="mb-2">{eyebrow}</Label>}
        <h1 className="font-display text-3xl font-semibold uppercase leading-[0.98] tracking-tight text-ink md:text-4xl">
          {title}
        </h1>
        {sub && <p className="mt-2 max-w-xl text-sm leading-relaxed text-ink-soft">{sub}</p>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

const STATUS_STYLE: Record<ApplicationStatus, string> = {
  PENDING: 'bg-paper-dim text-ink-soft border-line',
  SHORTLISTED: 'bg-business-dim text-business-ink border-business',
  ACCEPTED: 'bg-student-dim text-student border-student',
  REJECTED: 'bg-red-50 text-red-700 border-red-200',
}

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  return (
    <span
      className={cn(
        'inline-block shrink-0 rounded border px-2 py-1 font-display text-[10px] font-semibold uppercase tracking-[0.12em]',
        STATUS_STYLE[status]
      )}
    >
      {status.toLowerCase()}
    </span>
  )
}

/** Skill levels are a ladder: SELF is claimed, PLATFORM is proven here. */
const LEVEL_STYLE: Record<SkillLevel, string> = {
  SELF: 'border-line text-ink-soft',
  DOCUMENT: 'border-line text-ink',
  CONFIRMED: 'border-student/40 text-student',
  ASSESSED: 'border-student text-student',
  PLATFORM: 'border-ink bg-ink text-paper',
}

export function SkillChip({
  name,
  level,
  years,
}: {
  name: string
  level?: SkillLevel
  years?: string | null
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 border px-2 py-1 text-[10px] uppercase tracking-wide',
        level ? LEVEL_STYLE[level] : 'border-line text-ink-soft'
      )}
      title={level ? `Level: ${level.toLowerCase()}` : undefined}
    >
      {name}
      {years && <span className="opacity-60">{Number(years)}y</span>}
    </span>
  )
}

export function Avatar({
  name,
  url,
  size = 40,
}: {
  name: string
  url?: string
  size?: number
}) {
  const initials = (name || '?')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0])
    .join('')
    .toUpperCase()

  if (url) {
    return (
      <img
        src={url}
        alt={name}
        width={size}
        height={size}
        className="shrink-0 rounded-full object-cover"
        style={{ width: size, height: size }}
      />
    )
  }
  return (
    <span
      aria-hidden
      className="flex shrink-0 items-center justify-center rounded-full bg-ink font-display font-semibold text-paper"
      style={{ width: size, height: size, fontSize: size * 0.36 }}
    >
      {initials}
    </span>
  )
}

export function Field({
  label,
  hint,
  error,
  required,
  children,
}: {
  label: string
  hint?: string
  error?: string[] | string
  required?: boolean
  children: ReactNode
}) {
  const message = Array.isArray(error) ? error.join(' ') : error
  return (
    <label className="block">
      <Label className="mb-2">
        {label}
        {required && <span className="ml-1 text-student">*</span>}
      </Label>
      {children}
      {message ? (
        <span className="mt-1.5 block text-xs text-red-700">{message}</span>
      ) : hint ? (
        <span className="mt-1.5 block text-xs text-ink-soft">{hint}</span>
      ) : null}
    </label>
  )
}

export const inputClass =
  'w-full border border-line bg-white px-3 py-2.5 text-sm text-ink outline-none transition-colors duration-200 placeholder:text-ink-soft/55 focus:border-ink disabled:bg-paper-dim disabled:text-ink-soft'

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded bg-paper-dim', className)} />
}

export function EmptyState({
  title,
  body,
  action,
}: {
  title: string
  body?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center border border-dashed border-line bg-white/50 px-6 py-20 text-center">
      <p className="font-display text-lg font-semibold uppercase tracking-tight text-ink">{title}</p>
      {body && <p className="mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">{body}</p>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center border border-red-200 bg-red-50/60 px-6 py-16 text-center">
      <p className="font-display text-base font-semibold uppercase tracking-tight text-red-900">
        Something went wrong
      </p>
      <p className="mt-2 max-w-md whitespace-pre-line text-sm text-red-800">{message}</p>
      {onRetry && (
        <Button variant="ghost" className="mt-5" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  )
}

export function Tabs<T extends string>({
  tabs,
  value,
  onChange,
}: {
  tabs: { value: T; label: string; count?: number }[]
  value: T
  onChange: (next: T) => void
}) {
  return (
    <div className="mb-6 flex flex-wrap gap-1 border-b border-line">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          onClick={() => onChange(tab.value)}
          className={cn(
            '-mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-[13px] font-medium transition-colors duration-200',
            value === tab.value
              ? 'border-ink text-ink'
              : 'border-transparent text-ink-soft hover:text-ink'
          )}
        >
          {tab.label}
          {tab.count !== undefined && (
            <span
              className={cn(
                'rounded-full px-1.5 py-0.5 text-[10px] font-semibold',
                value === tab.value ? 'bg-ink text-paper' : 'bg-paper-dim text-ink-soft'
              )}
            >
              {tab.count}
            </span>
          )}
        </button>
      ))}
    </div>
  )
}

export function ConfirmDialog({
  open,
  title,
  body,
  confirmLabel = 'Confirm',
  tone = 'danger',
  pending,
  onConfirm,
  onCancel,
}: {
  open: boolean
  title: string
  body: string
  confirmLabel?: string
  tone?: 'danger' | 'primary'
  pending?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[250] flex items-center justify-center bg-ink/40 p-6 backdrop-blur-sm">
      <div className="w-full max-w-sm border border-line bg-white p-6 shadow-xl">
        <p className="font-display text-lg font-semibold uppercase tracking-tight text-ink">{title}</p>
        <p className="mt-2 text-sm leading-relaxed text-ink-soft">{body}</p>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel} disabled={pending}>
            Cancel
          </Button>
          <Button variant={tone === 'danger' ? 'danger' : 'primary'} onClick={onConfirm} loading={pending}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}

/* Formatters -------------------------------------------------------------- */

const inr = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 0,
})

/** Money arrives as a string so paise survive; format, never parse into math. */
export function money(amount: string | number | null | undefined) {
  if (amount === null || amount === undefined || amount === '') return '—'
  const value = typeof amount === 'string' ? Number(amount) : amount
  if (Number.isNaN(value)) return String(amount)
  return inr.format(value)
}

export function formatDate(iso: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

export function relativeDate(iso: string | null) {
  if (!iso) return '—'
  const then = new Date(iso).getTime()
  const minutes = Math.round((Date.now() - then) / 60000)
  if (minutes < 1) return 'Just now'
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours}h ago`
  const days = Math.round(hours / 24)
  if (days === 1) return 'Yesterday'
  if (days < 30) return `${days} days ago`
  return formatDate(iso)
}

export function clockTime(iso: string) {
  return new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

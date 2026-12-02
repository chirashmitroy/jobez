import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { cn } from '@/lib/utils'

type Kind = 'success' | 'error' | 'info'
type Toast = { id: number; kind: Kind; message: string }

const ToastContext = createContext<{
  show: (message: string, kind?: Kind) => void
} | null>(null)

let nextId = 1

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])

  const show = useCallback((message: string, kind: Kind = 'info') => {
    const id = nextId++
    setToasts((previous) => [...previous, { id, kind, message }])
    window.setTimeout(() => {
      setToasts((previous) => previous.filter((t) => t.id !== id))
    }, 4600)
  }, [])

  const dismiss = (id: number) => setToasts((previous) => previous.filter((t) => t.id !== id))

  return (
    <ToastContext.Provider value={{ show }}>
      {children}
      <div className="pointer-events-none fixed bottom-5 left-1/2 z-[300] flex w-[min(92vw,30rem)] -translate-x-1/2 flex-col gap-2">
        {toasts.map((toast) => {
          const Icon =
            toast.kind === 'success' ? CheckCircle2 : toast.kind === 'error' ? AlertTriangle : Info
          return (
            <div
              key={toast.id}
              role="status"
              className={cn(
                'pointer-events-auto flex items-start gap-3 border px-4 py-3 text-sm shadow-lg',
                'animate-[jz-toast-in_280ms_cubic-bezier(0.22,1,0.36,1)]',
                toast.kind === 'error'
                  ? 'border-red-300 bg-red-50 text-red-900'
                  : toast.kind === 'success'
                    ? 'border-ink bg-ink text-paper'
                    : 'border-line bg-white text-ink'
              )}
            >
              <Icon size={16} className="mt-0.5 shrink-0" />
              <span className="flex-1 whitespace-pre-line leading-relaxed">{toast.message}</span>
              <button
                onClick={() => dismiss(toast.id)}
                aria-label="Dismiss"
                className="shrink-0 opacity-50 transition-opacity hover:opacity-100"
              >
                <X size={14} />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside <ToastProvider>')
  return ctx.show
}

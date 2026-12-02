import { useLayoutEffect, useRef, useState } from 'react'
import { Search, Star, MapPin } from 'lucide-react'
import { ensureGsap } from '@/lib/gsap'
import { cn } from '@/lib/utils'
import { DUR, EASE, reveal } from '@/lib/motion'

export default function ProductReveal() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const rowRef = useRef<HTMLDivElement>(null)
  const [view, setView] = useState<'student' | 'business'>('student')

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()
    const ctx = gsap.context(() => {
      reveal('[data-reveal]', { trigger: sectionRef.current, start: 'top 78%', end: 'top 45%' })
    }, sectionRef)
    return () => ctx.revert()
  }, [])

  // Switching views is an animation too — same easing as everything else, so
  // the interaction belongs to the same system.
  useLayoutEffect(() => {
    const { gsap } = ensureGsap()
    if (!rowRef.current) return
    const tween = gsap.fromTo(rowRef.current, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: DUR.sm, ease: EASE.out })
    return () => {
      tween.kill()
    }
  }, [view])

  return (
    <section ref={sectionRef} className="border-b border-line bg-graphite py-24 text-paper md:py-32">
      <div className="mx-auto max-w-[1440px] px-6 md:px-12">
        <div className="mb-14 text-center">
          <span className="mb-4 block text-xs font-medium uppercase tracking-[0.2em] text-white/50">The product</span>
          <h2 className="font-display text-4xl font-semibold uppercase leading-[0.95] tracking-tight text-white md:text-6xl">
            This is JobEz.
          </h2>
        </div>

        <div data-reveal className="mx-auto max-w-3xl">
          <div className="mb-6 flex justify-center gap-2">
            <button
              onClick={() => setView('student')}
              className={cn(
                'rounded-md px-5 py-2.5 text-xs font-medium uppercase tracking-wide transition-colors duration-500',
                view === 'student' ? 'bg-student text-white' : 'bg-white/10 text-white/50 hover:bg-white/15'
              )}
            >
              Talent view
            </button>
            <button
              onClick={() => setView('business')}
              className={cn(
                'rounded-md px-5 py-2.5 text-xs font-medium uppercase tracking-wide transition-colors duration-500',
                view === 'business' ? 'bg-business text-ink' : 'bg-white/10 text-white/50 hover:bg-white/15'
              )}
            >
              Business view
            </button>
          </div>

          <div className="overflow-hidden rounded-lg border border-white/10 bg-white text-ink">
            <div className="flex items-center gap-2 border-b border-line bg-paper-dim px-4 py-3">
              <Search size={14} className="text-ink-soft" />
              <span className="text-xs text-ink-soft">
                {view === 'student' ? 'Search projects matching your skills' : 'Search talent for your next project'}
              </span>
            </div>

            <div className="p-6">
              <p className="mb-4 text-xs font-medium uppercase tracking-wide text-ink-soft">
                {view === 'student' ? 'Projects matching your skills' : 'Find talent for your next project'}
              </p>

              <div ref={rowRef}>
                {view === 'student' ? (
                  <div className="flex items-center justify-between gap-4 border border-line p-5">
                    <div>
                      <span className="mb-2 inline-block rounded bg-student-dim px-2 py-1 text-[10px] font-semibold text-student">
                        92% MATCH
                      </span>
                      <h4 className="font-display text-xl font-semibold text-ink">Café Website</h4>
                      <p className="text-sm text-ink-soft">₹5,000–8,000 · React · UI/UX</p>
                    </div>
                    <div className="flex items-center gap-1 text-xs text-ink-soft">
                      <MapPin size={12} /> Ahmedabad
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center justify-between gap-4 border border-line p-5">
                    <div>
                      <span className="mb-2 inline-block rounded bg-business-dim px-2 py-1 text-[10px] font-semibold text-business-ink">
                        96% MATCH
                      </span>
                      <h4 className="font-display text-xl font-semibold text-ink">Rahul Sharma</h4>
                      <p className="text-sm text-ink-soft">UI/UX + React</p>
                    </div>
                    <div className="flex items-center gap-1 text-xs text-ink-soft">
                      <Star size={12} className="fill-business text-business" /> 4.8
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

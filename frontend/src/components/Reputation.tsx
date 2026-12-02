import { useLayoutEffect, useRef } from 'react'
import { Star, ArrowRight, BadgeCheck } from 'lucide-react'
import { ensureGsap } from '@/lib/gsap'
import { reveal } from '@/lib/motion'

const PORTFOLIO = [
  { title: 'Café Website', tag: 'Web dev' },
  { title: 'Restaurant Branding', tag: 'Branding' },
  { title: 'Social Campaign', tag: 'Social' },
  { title: 'Video Project', tag: 'Motion' },
]

const FLOW = ['Projects', 'Experience', 'Reputation', 'Better opportunities']

export default function Reputation() {
  const sectionRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()
    const ctx = gsap.context(() => {
      reveal('[data-rep-head]', { trigger: sectionRef.current, start: 'top 80%', end: 'top 48%' })
      reveal('[data-card]', { trigger: sectionRef.current, start: 'top 70%', end: 'top 38%', x: -24, y: 0 })
      reveal('[data-thumb]', { trigger: sectionRef.current, start: 'top 70%', end: 'top 34%', y: 26, stagger: 0.08 })
      reveal('[data-flow]', { trigger: '[data-flow-row]', start: 'top 92%', end: 'top 62%', x: -16, y: 0, stagger: 0.09 })
    }, sectionRef)
    return () => ctx.revert()
  }, [])

  return (
    <section id="reputation" ref={sectionRef} className="border-b border-line bg-paper py-24 md:py-32">
      <div className="mx-auto max-w-[1440px] px-6 md:px-12">
        <div data-rep-head>
          <span className="mb-4 block text-xs font-medium uppercase tracking-[0.2em] text-student">Reputation</span>
          <h2 className="mb-16 font-display text-4xl font-semibold uppercase leading-[0.95] tracking-tight text-ink md:text-6xl">
            Good work builds
            <br />
            reputation.
          </h2>
        </div>

        <div className="grid grid-cols-1 gap-12 md:grid-cols-[280px_1fr]">
          <div data-card className="border border-line bg-white p-6">
            <div className="mb-4 flex items-center gap-2">
              <BadgeCheck size={16} className="text-student" />
              <span className="text-[10px] font-medium uppercase tracking-wide text-student">Verified work</span>
            </div>
            <h3 className="mb-1 font-display text-2xl font-semibold text-ink">Rahul Sharma</h3>
            <p className="mb-4 text-sm text-ink-soft">UI/UX Designer</p>
            <div className="flex flex-col gap-2.5 border-t border-line pt-4 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-ink-soft">Rating</span>
                <span className="flex items-center gap-1 font-medium text-ink">
                  <Star size={13} className="fill-business text-business" /> 4.8
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-ink-soft">Projects</span>
                <span className="font-medium text-ink">8</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-ink-soft">Completion</span>
                <span className="font-medium text-ink">100%</span>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            {PORTFOLIO.map((p) => (
              <div
                key={p.title}
                data-thumb
                data-cursor="view"
                className="group flex flex-col border border-line bg-white transition-transform duration-500 ease-out hover:-translate-y-1.5"
              >
                <div className="flex h-28 items-center justify-center bg-student-dim transition-colors duration-500 group-hover:bg-student">
                  <span className="font-display text-lg font-semibold text-student/60 transition-colors duration-500 group-hover:text-white">
                    {p.tag[0]}
                  </span>
                </div>
                <div className="p-3">
                  <p className="text-[10px] font-medium uppercase tracking-wide text-student">{p.tag}</p>
                  <p className="text-sm font-medium text-ink">{p.title}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div data-flow-row className="mt-16 flex flex-wrap items-center gap-3 border-t border-line pt-10">
          {FLOW.map((f, i) => (
            <div key={f} data-flow className="flex items-center gap-3">
              <span className="text-sm font-medium uppercase tracking-wide text-ink-soft">{f}</span>
              {i < FLOW.length - 1 && <ArrowRight size={14} className="text-student" />}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

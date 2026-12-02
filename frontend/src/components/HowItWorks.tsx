import { useLayoutEffect, useRef, useState } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { activeIndex, pinned, sequencePanels } from '@/lib/motion'

const STEPS = [
  { n: '01', title: 'Discover', copy: 'Find projects that match your skills, or talent that matches your brief.' },
  { n: '02', title: 'Match', copy: 'Both sides express interest. No bidding wars, no cold outreach.' },
  { n: '03', title: 'Connect', copy: 'Start a conversation directly — scope, budget and timeline, agreed upfront.' },
  { n: '04', title: 'Work', copy: 'Track the project from first draft to final delivery in one thread.' },
  { n: '05', title: 'Grow', copy: 'Completed work becomes verified reputation for the next opportunity.' },
]

export default function HowItWorks() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const panelRefs = useRef<HTMLDivElement[]>([])
  const barRef = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState(0)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const n = STEPS.length
      let current = -1

      const tl = gsap.timeline({
        scrollTrigger: pinned(sectionRef.current, '+=300%', {
          // Derived from progress, never from timeline callbacks. `tl.call()`
          // is direction-sensitive and gets skipped on fast or reversed scroll,
          // which is how the number ran ahead of the copy.
          onUpdate: (self) => {
            const i = activeIndex(self.progress, n)
            if (i !== current) {
              current = i
              setActive(i)
            }
            if (barRef.current) gsap.set(barRef.current, { scaleX: self.progress })
          },
        }),
      })

      sequencePanels(tl, panelRefs.current.slice(0, n))
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section id="how-it-works" ref={sectionRef} className="relative h-screen overflow-hidden bg-paper">
      <div className="mx-auto flex h-full max-w-[1440px] flex-col justify-center px-6 md:px-12">
        <span className="mb-10 block text-xs font-medium uppercase tracking-[0.2em] text-ink-soft">How it works</span>

        <div className="grid grid-cols-1 items-center gap-6 md:grid-cols-[auto_1fr] md:gap-14">
          <span className="font-display text-[24vw] font-semibold leading-none text-line md:text-[12vw]">
            {STEPS[active].n}
          </span>

          <div className="relative h-44 md:h-48">
            {STEPS.map((s, i) => (
              <div
                key={s.n}
                ref={(el) => {
                  if (el) panelRefs.current[i] = el
                }}
                className="absolute inset-0 flex flex-col justify-center opacity-0"
              >
                <h3 className="mb-3 font-display text-4xl font-semibold uppercase tracking-tight text-ink md:text-5xl">
                  {s.title}
                </h3>
                <p className="max-w-md text-lg text-ink-soft">{s.copy}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="relative mt-12 h-1 w-full overflow-hidden rounded-full bg-line">
          <div ref={barRef} className="h-full w-full origin-left rounded-full bg-ink" style={{ transform: 'scaleX(0)' }} />
        </div>
        <div className="mt-3 flex justify-between">
          {STEPS.map((s, i) => (
            <span
              key={s.n}
              className={`text-[10px] font-medium uppercase tracking-[0.14em] transition-colors duration-500 ${
                i <= active ? 'text-ink' : 'text-line'
              }`}
            >
              {s.title}
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}

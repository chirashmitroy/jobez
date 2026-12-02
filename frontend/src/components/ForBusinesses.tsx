import { useLayoutEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { docPriority, EASE, SCRUB, STEP } from '@/lib/motion'

const BENEFITS = [
  'Affordable digital work',
  'Local talent',
  'Portfolio-based discovery',
  'Skill matching',
  'Trusted relationships',
]

export default function ForBusinesses() {
  const sectionRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      // Deliberately the exact mirror of ForStudents: same trigger points, same
      // durations, same stagger, opposite direction. They are a matched pair and
      // should read as one gesture repeated.
      const tl = gsap.timeline({
        scrollTrigger: {
          trigger: sectionRef.current,
          start: 'top 82%',
          end: 'top 30%',
          scrub: SCRUB,
          invalidateOnRefresh: true,
          refreshPriority: docPriority(sectionRef.current),
        },
      })

      tl.fromTo('[data-heading-b]', { opacity: 0, y: 36 }, { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.5 }, 0)
        .fromTo(
          '[data-benefit-b]',
          { opacity: 0, x: 36 },
          { opacity: 1, x: 0, ease: EASE.scrub, duration: 0.5, stagger: STEP },
          0.12
        )
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section id="for-businesses" ref={sectionRef} className="border-b border-line bg-business text-ink">
      <div className="mx-auto grid max-w-[1440px] grid-cols-1 gap-12 px-6 py-24 md:grid-cols-2 md:px-12 md:py-32">
        <div className="order-2 flex flex-col justify-center gap-1 md:order-1">
          {BENEFITS.map((b, i) => (
            <div
              key={b}
              data-benefit-b
              data-cursor="view"
              className="group flex items-baseline gap-4 border-b border-ink/20 py-4 transition-[gap] duration-500 first:border-t hover:gap-6"
            >
              <span className="font-display text-sm text-ink/40 transition-colors duration-500 group-hover:text-ink">
                0{i + 1}
              </span>
              <span className="font-display text-2xl font-medium uppercase tracking-tight transition-transform duration-500 group-hover:translate-x-1 md:text-3xl">
                {b}
              </span>
            </div>
          ))}
        </div>

        <div data-heading-b className="order-1 md:order-2">
          <span className="mb-6 block text-xs font-medium uppercase tracking-[0.2em] text-ink/60">For businesses</span>
          <h2 className="font-display text-4xl font-semibold uppercase leading-[0.98] tracking-tight md:text-6xl">
            Your business
            <br />
            deserves the
            <br />
            right talent.
          </h2>
        </div>
      </div>
    </section>
  )
}

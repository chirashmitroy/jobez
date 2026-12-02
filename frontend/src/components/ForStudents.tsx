import { useLayoutEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { docPriority, EASE, SCRUB, STEP } from '@/lib/motion'

const BENEFITS = ['Discover projects', 'Earn', 'Build a portfolio', 'Gain verified experience', 'Build reputation']

export default function ForStudents() {
  const sectionRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      // Heading and list on ONE scrubbed timeline. They used to be two separate
      // one-shot tweens, so scrolling up could leave the heading settled while
      // the rows were still offset — the drift between the two halves of the
      // blue and yellow sections. Scrubbed, both halves are always at the same
      // point in the same gesture.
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

      tl.fromTo('[data-heading]', { opacity: 0, y: 36 }, { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.5 }, 0)
        .fromTo(
          '[data-benefit]',
          { opacity: 0, x: -36 },
          { opacity: 1, x: 0, ease: EASE.scrub, duration: 0.5, stagger: STEP },
          0.12
        )
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section id="for-students" ref={sectionRef} className="border-b border-line bg-student text-white">
      <div className="mx-auto grid max-w-[1440px] grid-cols-1 gap-12 px-6 py-24 md:grid-cols-2 md:px-12 md:py-32">
        <div data-heading>
          <span className="mb-6 block text-xs font-medium uppercase tracking-[0.2em] text-white/60">For talent</span>
          <h2 className="font-display text-4xl font-semibold uppercase leading-[0.98] tracking-tight md:text-6xl">
            Your skills
            <br />
            deserve real
            <br />
            work.
          </h2>
        </div>

        <div className="flex flex-col justify-center gap-1">
          {BENEFITS.map((b, i) => (
            <div
              key={b}
              data-benefit
              data-cursor="view"
              className="group flex items-baseline gap-4 border-b border-white/15 py-4 transition-[gap] duration-500 first:border-t hover:gap-6"
            >
              <span className="font-display text-sm text-white/40 transition-colors duration-500 group-hover:text-white">
                0{i + 1}
              </span>
              <span className="font-display text-2xl font-medium uppercase tracking-tight transition-transform duration-500 group-hover:translate-x-1 md:text-3xl">
                {b}
              </span>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

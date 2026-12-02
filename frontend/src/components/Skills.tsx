import { useLayoutEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { docPriority, prefersReducedMotion, reveal } from '@/lib/motion'

/**
 * Each phrase appears ONCE. Odd rows drift right, even rows drift left, driven
 * by scroll position.
 *
 * Why it felt jumpy before: the travel was mapped across the section's own
 * height (`top bottom` → `bottom top`). That window is short, so a normal wheel
 * gesture consumed a large slice of the movement at once — the rows lurched.
 * Here the window is stretched well past the section on both sides and the
 * distances are smaller, so the same wheel gesture produces a slow drift. Less
 * distance over more scroll is what makes it read as satisfying rather than
 * frantic.
 */
const ROWS = [
  { text: 'WEB DEVELOPMENT', size: 'text-[16vw] md:text-[12vw]', start: 0,   dir: 1,  travel: 10,  tone: 'text-ink' },
  { text: 'UI/UX DESIGN',    size: 'text-[11vw] md:text-[7vw]',  start: 14,  dir: -1, travel: 13, tone: 'text-student' },
  { text: 'VIDEO EDITING',   size: 'text-[17vw] md:text-[14vw]', start: 0,   dir: 1,  travel: 7,  tone: 'text-ink/85' },
  { text: 'AI + AUTOMATION', size: 'text-[16vw] md:text-[12vw]', start: 0,   dir: -1, travel: 9,  tone: 'text-student' },
  { text: 'BRANDING',        size: 'text-[13vw] md:text-[9vw]', start: -18, dir: 1,  travel: 13, tone: 'text-business-ink' },
  { text: 'SOCIAL MEDIA',    size: 'text-[10vw] md:text-[6vw]',  start: 16,  dir: -1, travel: 15, tone: 'text-ink/70' },
  { text: 'CONTENT',         size: 'text-[17vw] md:text-[13vw]', start: -14, dir: 1,  travel: 11, tone: 'text-ink' },
]

export default function Skills() {
  const sectionRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap, ScrollTrigger } = ensureGsap()

    const ctx = gsap.context(() => {
      reveal('[data-skills-head]', { trigger: sectionRef.current, start: 'top 85%', end: 'top 55%' })

      if (prefersReducedMotion()) return

      const rows = gsap.utils.toArray<HTMLElement>('[data-skill-row]')
      const vw = () => window.innerWidth / 100

      rows.forEach((row, i) => {
        const { start, dir, travel } = ROWS[i]

        // `quickTo` + a scroll-position read, instead of a scrubbed tween.
        //
        // A scrub eases the TIMELINE toward the scroll position, so a fast
        // wheel flick still drags the rows through their whole travel and only
        // softens the landing. This eases the POSITION itself every frame with
        // a fixed follow rate, so the rows can never move faster than that rate
        // no matter how hard you scroll — a flick becomes a glide.
        const xTo = gsap.quickTo(row, 'x', { duration: 1.4, ease: 'power2.out' })

                const st = ScrollTrigger.create({
          trigger: sectionRef.current,
          refreshPriority: docPriority(sectionRef.current),
          // Deliberately far wider than the section: the movement is spread
          // over ~2.5 screens of scrolling instead of one, so it drifts.
          start: 'top bottom+=60%',
          end: 'bottom top-=60%',
          onUpdate: (self) => {
            const p = self.progress - 0.5 // -0.5 → 0.5, centred on the section
            xTo((start + dir * travel * p) * vw())
          },
          // Re-place on refresh too, or the rows keep the offset they had
          // against the old measurements until you scroll again.
          onRefresh: (self) => xTo((start + dir * travel * (self.progress - 0.5)) * vw()),
        })

        // Position must be correct on arrival, not only once you move.
        xTo((start + dir * travel * (st.progress - 0.5)) * vw())
      })
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section ref={sectionRef} className="relative overflow-hidden border-b border-line bg-paper py-28 md:py-40">
      <div data-skills-head className="mx-auto mb-16 max-w-[1440px] px-6 md:px-12">
        <span className="mb-4 block text-xs font-medium uppercase tracking-[0.2em] text-student">Supply — 01</span>
        <h2 className="font-display text-4xl font-semibold uppercase leading-[0.95] tracking-tight text-ink md:text-6xl">
          Skills are
          <br />
          everywhere.
        </h2>
      </div>

      <div className="flex flex-col gap-1 md:gap-3">
        {ROWS.map((r) => (
          <div key={r.text} className="flex w-full justify-center overflow-hidden">
            <span
              data-skill-row
              className={`whitespace-nowrap font-display font-semibold uppercase leading-[0.9] tracking-tight will-change-transform ${r.size} ${r.tone}`}
            >
              {r.text}
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}
import { useLayoutEffect, useRef } from 'react'
import { MapPin, Star, Clock } from 'lucide-react'
import { ensureGsap } from '@/lib/gsap'
import { EASE, pinned, pointerParallax, reveal } from '@/lib/motion'

export default function Discovery() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const projectRef = useRef<HTMLDivElement>(null)
  const studentRef = useRef<HTMLDivElement>(null)
  const headingRef = useRef<HTMLDivElement>(null)
  const linkRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia()

      mm.add('(min-width: 768px)', () => {
        const tl = gsap.timeline({ scrollTrigger: pinned(sectionRef.current, '+=200%') })

        // Both cards are driven by ONE property for the whole sequence.
        // Mixing xPercent on the way in with x on the way out meant two units
        // fighting over the same matrix, and they never reversed to the same
        // place — that was the drift between the halves.
        tl.fromTo(
          projectRef.current,
          { xPercent: 120, opacity: 0, rotate: 5 },
          { xPercent: 0, opacity: 1, rotate: 0, ease: EASE.scrub, duration: 0.58 },
          0
        )
          .fromTo(
            studentRef.current,
            { xPercent: -120, opacity: 0, rotate: -5 },
            { xPercent: 0, opacity: 1, rotate: 0, ease: EASE.scrub, duration: 0.58 },
            0
          )
          .fromTo(
            linkRef.current,
            { scaleX: 0, opacity: 0 },
            { scaleX: 1, opacity: 1, ease: EASE.scrub, duration: 0.2 },
            0.5
          )
          .fromTo(
            headingRef.current,
            { opacity: 1, y: 0 },
            { opacity: 0.28, y: -16, ease: EASE.scrub, duration: 0.2, immediateRender: false },
            0.6
          )
          // The overlap: mirrored distance, mirrored easing, one gesture.
          .fromTo(
            projectRef.current,
            { xPercent: 0 },
            { xPercent: -10, ease: EASE.scrub, duration: 0.3, immediateRender: false },
            0.7
          )
          .fromTo(
            studentRef.current,
            { xPercent: 0 },
            { xPercent: 10, ease: EASE.scrub, duration: 0.3, immediateRender: false },
            0.7
          )
      })

      mm.add('(max-width: 767px)', () => {
        reveal([studentRef.current, projectRef.current], {
          trigger: sectionRef.current,
          start: 'top 70%',
          end: 'top 30%',
          y: 34,
          stagger: 0.12,
        })
      })
    }, sectionRef)

    const stops = [
      pointerParallax(projectRef.current, { strength: 14 }),
      pointerParallax(studentRef.current, { strength: 14 }),
    ]

    return () => {
      ctx.revert()
      stops.forEach((s) => s())
    }
  }, [])

  return (
    <section ref={sectionRef} className="relative h-screen overflow-hidden bg-paper">
      <div className="mx-auto flex h-full max-w-[1440px] flex-col justify-center px-6 md:px-12">
        <div ref={headingRef} className="pointer-events-none mb-10 text-center md:mb-16">
          <span className="mb-3 block text-xs font-medium uppercase tracking-[0.2em] text-ink-soft">Discovery</span>
          <h2 className="font-display text-5xl font-semibold uppercase leading-none tracking-tight text-ink md:text-7xl">
            Find what fits.
          </h2>
        </div>

        {/* A three-column bed keeps the pair optically centred and closes the
            dead space the absolute positioning used to leave in the middle. */}
        <div className="relative grid grid-cols-1 items-center gap-6 md:grid-cols-[1fr_auto_1fr] md:gap-10">
          <div ref={studentRef} data-cursor="view" className="mx-auto w-full max-w-sm border border-line bg-ink p-6 text-paper">
            <div className="mb-4 flex items-center justify-between">
              <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-student-soft">
                Verified talent
              </span>
              <span className="rounded bg-student/20 px-2 py-1 text-[10px] font-semibold text-student-soft">4.8 ★</span>
            </div>
            <h3 className="mb-1 font-display text-2xl font-semibold text-paper">Rahul Sharma</h3>
            <p className="mb-4 text-sm text-paper/60">UI/UX Designer</p>
            <div className="mb-4 grid grid-cols-3 gap-1.5">
              {[0, 1, 2].map((i) => (
                <div key={i} className="h-16 border border-white/10 bg-white/5" />
              ))}
            </div>
            <div className="flex items-center justify-between border-t border-white/10 pt-3 text-xs text-paper/60">
              <span className="flex items-center gap-1">
                <Star size={12} className="fill-student-soft text-student-soft" /> 8 projects
              </span>
              <span>100% completion</span>
            </div>
          </div>

          <div ref={linkRef} className="mx-auto hidden h-px w-24 origin-center bg-line md:block" />

          <div ref={projectRef} data-cursor="view" className="mx-auto w-full max-w-sm border border-line bg-white p-6 shadow-sm">
            <div className="mb-4 flex items-center justify-between">
              <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-business-ink">
                Business project
              </span>
              <span className="rounded bg-business-dim px-2 py-1 text-[10px] font-semibold text-business-ink">
                92% MATCH
              </span>
            </div>
            <h3 className="mb-1 font-display text-2xl font-semibold text-ink">Café Website</h3>
            <p className="mb-4 text-sm text-ink-soft">Brew Corner Café</p>
            <div className="mb-4 flex flex-wrap gap-1.5">
              {['React', 'UI/UX', 'Responsive'].map((t) => (
                <span key={t} className="rounded border border-line px-2 py-1 text-[10px] uppercase tracking-wide text-ink-soft">
                  {t}
                </span>
              ))}
            </div>
            <div className="flex items-center justify-between border-t border-line pt-3 text-xs text-ink-soft">
              <span className="font-medium text-ink">₹5,000–8,000</span>
              <span className="flex items-center gap-1">
                <Clock size={12} /> 4–6 days
              </span>
              <span className="flex items-center gap-1">
                <MapPin size={12} /> Ahmedabad
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

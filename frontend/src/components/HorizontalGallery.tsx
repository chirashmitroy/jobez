import { useLayoutEffect, useRef, type ReactNode } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { EASE, pinned } from '@/lib/motion'

export default function HorizontalGallery({
  id,
  header,
  children,
  dark = false,
}: {
  id?: string
  header: ReactNode
  children: ReactNode
  dark?: boolean
}) {
  const sectionRef = useRef<HTMLDivElement>(null)
  const trackRef = useRef<HTMLDivElement>(null)
  const headerRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const mm = gsap.matchMedia()

      mm.add('(min-width: 768px)', () => {
        const track = trackRef.current!
        const getDistance = () => Math.max(track.scrollWidth - window.innerWidth + 48, 0)

        // ONE ScrollTrigger, on one timeline.
        //
        // Passing the same config object to two tweens does not share a
        // trigger — GSAP builds one per tween, so the section was pinned twice.
        // Two pins mean two pin-spacers, and the second was an empty div with
        // no background: that was the screens of blank paper.
                const tl = gsap.timeline({
          scrollTrigger: pinned(sectionRef.current, () => `+=${getDistance() * 1.15}`),
        })

        tl.to(track, { x: () => -getDistance(), ease: EASE.scrub, duration: 1 }, 0).to(
          headerRef.current,
          { x: () => getDistance() * 0.05, opacity: 0.6, ease: EASE.scrub, duration: 1 },
          0
        )
      })
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section
      id={id}
      ref={sectionRef}
      data-hscroll
      className={`relative overflow-hidden border-b border-line ${dark ? 'bg-graphite text-paper' : 'bg-paper text-ink'}`}
    >
      <div className="flex h-screen flex-col justify-center py-10 md:py-0">
        <div ref={headerRef} className="mx-auto mb-8 w-full max-w-[1440px] shrink-0 px-6 md:mb-10 md:px-12">
          {header}
        </div>
        <div
          ref={trackRef}
          data-cursor="drag"
          className="no-scrollbar flex shrink-0 snap-x snap-mandatory items-start gap-6 overflow-x-auto pl-6 will-change-transform md:snap-none md:gap-8 md:overflow-visible md:pl-12"
        >
          {children}
        </div>
      </div>
    </section>
  )
}

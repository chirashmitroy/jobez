import { useLayoutEffect, useRef } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { ensureGsap } from '@/lib/gsap'
import { EASE, SCRUB, STEP, docPriority, magnetic } from '@/lib/motion'

export default function FinalCTA() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const ctaARef = useRef<HTMLAnchorElement>(null)
  const ctaBRef = useRef<HTMLAnchorElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      gsap
        .timeline({
          scrollTrigger: {
            trigger: sectionRef.current,
            start: 'top 85%',
            end: 'top 35%',
            scrub: SCRUB,
            invalidateOnRefresh: true,
            refreshPriority: docPriority(sectionRef.current),
          },
        })
        .fromTo('[data-final-head]', { opacity: 0, y: 36 }, { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.5 }, 0)
        .fromTo('[data-final-sub]', { opacity: 0, y: 26 }, { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.5 }, 0.12)
        .fromTo(
          '[data-final-cta]',
          { opacity: 0, y: 22 },
          { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.5, stagger: STEP },
          0.22
        )
    }, sectionRef)

    const stops = [magnetic(ctaARef.current), magnetic(ctaBRef.current)]

    return () => {
      ctx.revert()
      stops.forEach((s) => s())
    }
  }, [])

  return (
    <section id="final-cta" ref={sectionRef} className="border-b border-line bg-ink py-32 text-paper md:py-44">
      <div className="mx-auto max-w-[1440px] px-6 text-center md:px-12">
        <h2
          data-final-head
          className="mx-auto max-w-4xl font-display text-4xl font-semibold uppercase leading-[0.98] tracking-tight md:text-7xl"
        >
          Your next project is
          <br />
          closer than you think.
        </h2>
        <p data-final-sub className="mx-auto mt-8 max-w-md text-lg text-white/60">
          Whether you're looking for work or looking for talent, start local.
        </p>
        <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
          <a
            ref={ctaARef}
            data-final-cta
            href="/app?side=talent"
            className="inline-flex items-center gap-2 rounded-md bg-student px-8 py-4 text-sm font-medium text-white transition-colors hover:bg-student-soft"
          >
            I'm Looking for Work <ArrowUpRight size={15} />
          </a>
          <a
            ref={ctaBRef}
            data-final-cta
            href="/app?side=business"
            className="inline-flex items-center gap-2 rounded-md bg-business px-8 py-4 text-sm font-medium text-ink transition-colors hover:bg-business-soft"
          >
            I'm a Business <ArrowUpRight size={15} />
          </a>
        </div>
      </div>
    </section>
  )
}

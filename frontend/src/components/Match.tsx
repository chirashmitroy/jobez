import { useLayoutEffect, useRef } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { ensureGsap, smoothScrollTo } from '@/lib/gsap'
import { EASE, magnetic, pinned } from '@/lib/motion'

export default function Match() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const blueRef = useRef<HTMLDivElement>(null)
  const yellowRef = useRef<HTMLDivElement>(null)
  const pctRef = useRef<HTMLSpanElement>(null)
  const pctWrapRef = useRef<HTMLDivElement>(null)
  const matchRef = useRef<HTMLDivElement>(null)
  const finalRef = useRef<HTMLDivElement>(null)
  const ctaRef = useRef<HTMLAnchorElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const counter = { val: 0 }
      const tl = gsap.timeline({ scrollTrigger: pinned(sectionRef.current, '+=300%') })

      tl.fromTo(
        blueRef.current,
        { x: () => -window.innerWidth * 0.42, scale: 0.85 },
        { x: 0, scale: 1, ease: EASE.scrub, duration: 0.28 },
        0
      )
        .fromTo(
          yellowRef.current,
          { x: () => window.innerWidth * 0.42, scale: 0.85 },
          { x: 0, scale: 1, ease: EASE.scrub, duration: 0.28 },
          0
        )
        .fromTo(pctWrapRef.current, { opacity: 0, scale: 0.82 }, { opacity: 1, scale: 1, ease: EASE.scrub, duration: 0.16 }, 0.14)
        .fromTo(
          counter,
          { val: 0 },
          {
            val: 92,
            ease: EASE.scrub,
            duration: 0.18,
            // onUpdate fires on reverse too, so the number counts back down
            // rather than freezing at 92.
            onUpdate: () => {
              if (pctRef.current) pctRef.current.textContent = String(Math.round(counter.val))
            },
          },
          0.14
        )
        .fromTo(
          [blueRef.current, yellowRef.current],
          { opacity: 1, scale: 1 },
          { opacity: 0.16, scale: 0.88, ease: EASE.scrub, duration: 0.16, immediateRender: false },
          0.32
        )
        .fromTo(
          pctWrapRef.current,
          { opacity: 1, scale: 1, filter: 'blur(0px)' },
          { opacity: 0, scale: 1.35, filter: 'blur(10px)', ease: EASE.scrub, duration: 0.12, immediateRender: false },
          0.42
        )
        .fromTo(
          matchRef.current,
          { opacity: 0, scale: 0.55, filter: 'blur(12px)' },
          { opacity: 1, scale: 1, filter: 'blur(0px)', ease: EASE.scrub, duration: 0.18 },
          0.48
        )
        .fromTo(matchRef.current, { scale: 1 }, { scale: 1.1, ease: EASE.scrub, duration: 0.14, immediateRender: false }, 0.66)
        .fromTo(
          matchRef.current,
          { opacity: 1 },
          { opacity: 0.12, ease: EASE.scrub, duration: 0.12, immediateRender: false },
          0.78
        )
        .fromTo(finalRef.current, { opacity: 0, y: 30 }, { opacity: 1, y: 0, ease: EASE.scrub, duration: 0.18 }, 0.84)
    }, sectionRef)

    const stop = magnetic(ctaRef.current)

    return () => {
      ctx.revert()
      stop()
    }
  }, [])

  return (
    <section ref={sectionRef} className="relative h-screen overflow-hidden bg-paper">
      <div className="relative flex h-full items-center justify-center">
        <div ref={blueRef} className="absolute h-36 w-36 rounded-full bg-student md:h-40 md:w-40" style={{ willChange: 'transform' }} />
        <div ref={yellowRef} className="absolute h-36 w-36 rounded-full bg-business md:h-40 md:w-40" style={{ willChange: 'transform' }} />

        <div ref={pctWrapRef} className="pointer-events-none absolute z-10 opacity-0">
          <span className="font-display text-[18vw] font-semibold leading-none tracking-tight text-ink md:text-[9vw]">
            <span ref={pctRef}>0</span>%
          </span>
        </div>

        <div ref={matchRef} className="pointer-events-none absolute z-10 opacity-0">
          <span className="font-display text-[20vw] font-semibold uppercase leading-none tracking-tighter text-ink md:text-[11vw]">
            MATCH
          </span>
        </div>

        <div ref={finalRef} className="absolute z-20 flex flex-col items-center gap-6 px-6 text-center opacity-0">
          <p className="font-display text-3xl font-semibold uppercase tracking-tight text-ink md:text-4xl">
            Both sides said yes.
          </p>
          <a
            ref={ctaRef}
            href="#workflow"
            onClick={(e) => {
              e.preventDefault()
              smoothScrollTo('#workflow')
            }}
            className="inline-flex items-center gap-2 rounded-md bg-ink px-7 py-4 text-sm font-medium text-paper transition-colors hover:bg-student"
          >
            Start Conversation <ArrowUpRight size={15} />
          </a>
        </div>
      </div>
    </section>
  )
}

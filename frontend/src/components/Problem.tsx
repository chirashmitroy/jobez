import { useLayoutEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { EASE, pinned, pointerParallax, prefersReducedMotion, reveal } from '@/lib/motion'

// Placement is a Poisson-disc scatter, not a grid.
//
// The index formula (`top: 10 + (i*37)%76`) walked a repeating diagonal, so
// the chips fell into two tight bands. Jittering a 4x3 grid fixed the spacing
// but kept the lattice underneath — that residual alignment is what still read
// as linear. These points were sampled at random and rejected whenever they
// landed within 23 units of an existing one: even spacing with no underlying
// structure to spot. Picked from 400 candidate sets by fewest shared row and
// column coordinates.
const NOISE = [
  { text: 'DESIGNER NEEDED URGENT', top: 86, left: 36, rot: 3.7 },
  { text: 'CHEAP LOGO FAST', top: 8, left: 16, rot: 0.3 },
  { text: 'REMOTE ONLY GLOBAL BID', top: 53, left: 66, rot: 1.4 },
  { text: 'ANY EXPERIENCE OK', top: 43, left: 23, rot: -0.4 },
  { text: 'LOWEST PRICE WINS', top: 61, left: 45, rot: -2.4 },
  { text: 'CONTACT NOW 24/7', top: 33, left: 77, rot: -0.9 },
  { text: '500+ APPLICANTS', top: 81, left: 59, rot: 0.7 },
  { text: 'RATING UNVERIFIED', top: 31, left: 51, rot: -3.6 },
  { text: 'RUSH JOB NO BRIEF', top: 67, left: 18, rot: 3.8 },
  { text: 'BUDGET? DM ME', top: 10, left: 58, rot: -3.3 },
  { text: 'PORTFOLIO OPTIONAL', top: 17, left: 35, rot: 2.4 },
  { text: 'REPLY FAST PLEASE', top: 83, left: 3, rot: 0.2 },
  { text: 'NO BRIEF PROVIDED', top: 12, left: 78, rot: -3.8 },
  { text: 'UNPAID TRIAL TASK', top: 72, left: 79, rot: 0.5 },
  { text: 'MUST START TODAY', top: 26, left: 5, rot: -1.4 },
  { text: 'SEND SAMPLES FIRST', top: 51, left: 3, rot: -2.4 },
]


export default function Problem() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const chaosRef = useRef<HTMLDivElement>(null)
  const quietRef = useRef<HTMLDivElement>(null)
  const chipsWrapRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      reveal('[data-problem]', { trigger: sectionRef.current, start: 'top 72%', end: 'top 35%', stagger: 0.1 })

      const chips = gsap.utils.toArray<HTMLElement>('[data-chip]')
      gsap.set(chips, { willChange: 'transform, opacity, filter' })

      // Idle drift on its own clock, so the noise is never frozen even when the
      // page is still. Runs on `yPercent`/`xPercent` so it can't collide with
      // the scrubbed scale/opacity tweens below.
      if (!prefersReducedMotion()) {
        chips.forEach((chip, i) => {
          gsap.to(chip, {
            yPercent: (i % 3) * 14 + 12,
            xPercent: ((i % 4) - 1.5) * 12,
            duration: 6 + (i % 5),
            repeat: -1,
            yoyo: true,
            ease: 'sine.inOut',
            delay: i * 0.1,
          })
        })
      }

      const tl = gsap.timeline({ scrollTrigger: pinned(chaosRef.current, '+=170%') })

      // The noise is already on screen when the pin starts. Arriving at an
      // empty black frame and waiting for it to populate was dead scroll.
      tl.fromTo(
        chips,
        { opacity: 0.5, scale: 0.94, filter: 'blur(3px)' },
        {
          opacity: 1,
          scale: 1,
          filter: 'blur(0px)',
          stagger: { each: 0.012, from: 'center' },
          ease: EASE.scrub,
          duration: 0.2,
        },
        0
      )
        // Out: slow, edges first, so the centre holds longest and it reads as
        // the noise receding rather than being switched off.
        .fromTo(
          chips,
          { opacity: 1, scale: 1, filter: 'blur(0px)' },
          {
            opacity: 0,
            scale: 0.82,
            filter: 'blur(12px)',
            stagger: { each: 0.02, from: 'edges' },
            ease: EASE.scrub,
            duration: 0.28,
            immediateRender: false,
          },
          0.4
        )
        .fromTo(
          quietRef.current,
          { opacity: 0, y: 30, filter: 'blur(8px)' },
          { opacity: 1, y: 0, filter: 'blur(0px)', ease: EASE.scrub, duration: 0.26 },
          0.6
        )
    }, sectionRef)

    const stop = pointerParallax(chipsWrapRef.current, { strength: 24 })

    return () => {
      ctx.revert()
      stop()
    }
  }, [])

  return (
    <section ref={sectionRef} className="bg-graphite text-paper">
      <div className="mx-auto max-w-[1440px] px-6 py-28 md:px-12 md:py-40">
        <h2 className="max-w-3xl font-display text-4xl font-semibold uppercase leading-[1.05] tracking-tight md:text-6xl">
          But finding the right person shouldn't be this hard.
        </h2>

        <div className="mt-24 grid grid-cols-1 gap-16 border-t border-white/10 pt-16 md:grid-cols-3 md:gap-10">
          <div data-problem>
            <span className="mb-6 block text-xs font-medium uppercase tracking-[0.2em] text-white/40">
              01 — Agency Cost
            </span>
            <div className="mb-6 flex gap-1 font-display text-6xl font-semibold text-business-soft/70 md:text-7xl">
              <span>₹</span>
              <span className="opacity-70">₹</span>
              <span className="opacity-40">₹</span>
            </div>
            <p className="max-w-xs text-[15px] leading-relaxed text-white/55">
              Small businesses often need small digital tasks without the overhead of a full agency retainer.
            </p>
          </div>

          <div data-problem>
            <span className="mb-6 block text-xs font-medium uppercase tracking-[0.2em] text-white/40">
              02 — Experience Gap
            </span>
            <div className="mb-6 flex items-center gap-1">
              {[1, 1, 1, 0, 0, 0, 0].map((filled, i) => (
                <span key={i} className={`h-8 flex-1 ${filled ? 'bg-student-soft/70' : 'bg-white/10'}`} />
              ))}
            </div>
            <p className="max-w-xs text-[15px] leading-relaxed text-white/55">
              Skilled people have real ability but few real projects — every portfolio stalls at the same unfinished line.
            </p>
          </div>

          <div data-problem>
            <span className="mb-6 block text-xs font-medium uppercase tracking-[0.2em] text-white/40">
              03 — Discovery Noise
            </span>
            <div className="relative mb-6 h-24 overflow-hidden">
              <span className="absolute left-2 top-1 rotate-[-6deg] rounded border border-white/15 px-2 py-1 text-[10px] uppercase text-white/40">
                Freelance board
              </span>
              <span className="absolute left-16 top-9 rotate-[4deg] rounded border border-white/15 px-2 py-1 text-[10px] uppercase text-white/30">
                Global bids
              </span>
              <span className="absolute left-6 top-16 rotate-[-2deg] rounded border border-white/15 px-2 py-1 text-[10px] uppercase text-white/50">
                1,204 results
              </span>
            </div>
            <p className="max-w-xs text-[15px] leading-relaxed text-white/55">
              Global platforms bury a fair local price under a flood of anonymous, unverifiable bids.
            </p>
          </div>
        </div>
      </div>

      <div ref={chaosRef} className="relative flex h-screen items-center justify-center overflow-hidden">
        <div ref={chipsWrapRef} className="pointer-events-none absolute inset-0">
          {NOISE.map((n) => (
            <span
              key={n.text}
              data-chip
              className="absolute whitespace-nowrap rounded border border-white/15 px-3 py-1.5 text-[11px] uppercase tracking-wide text-white/50"
              style={{ top: `${n.top}%`, left: `${n.left}%`, rotate: `${n.rot}deg` }}
            >
              {n.text}
            </span>
          ))}
        </div>
        <div ref={quietRef} className="relative z-10 px-6 text-center opacity-0">
          <p className="font-display text-4xl font-semibold uppercase leading-tight tracking-tight text-white md:text-6xl">
            There has to be
            <br />a better way.
          </p>
        </div>
      </div>
    </section>
  )
}
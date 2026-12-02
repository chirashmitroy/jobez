import { useLayoutEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { EASE, pinned, pointerParallax } from '@/lib/motion'

/**
 * Coordinates are in a 1200×700 space rather than 100×70.
 *
 * The old viewBox meant a node radius of 0.96 user units, and with
 * `preserveAspectRatio="slice"` on a 2560px display that scaled up ~25×: the
 * "small dots" rendered as 24px blobs and the hairlines as 4px bars. Working
 * near pixel scale keeps every stroke and radius meaning what it says.
 */

type Node = { x: number; y: number; kind: 'student' | 'business' | 'project'; r: number }

const NODES: Node[] = [
  { x: 600, y: 300, kind: 'student', r: 7 },
  { x: 696, y: 340, kind: 'business', r: 7 },
  { x: 648, y: 400, kind: 'project', r: 5 },
  { x: 528, y: 240, kind: 'business', r: 5.5 },
  { x: 756, y: 220, kind: 'student', r: 5.5 },
  { x: 408, y: 360, kind: 'student', r: 5 },
  { x: 840, y: 420, kind: 'business', r: 5 },
  { x: 336, y: 200, kind: 'project', r: 4 },
  { x: 912, y: 260, kind: 'project', r: 4 },
  { x: 480, y: 520, kind: 'business', r: 5 },
  { x: 792, y: 560, kind: 'student', r: 5 },
  { x: 240, y: 460, kind: 'student', r: 4.5 },
  { x: 984, y: 480, kind: 'business', r: 4.5 },
  { x: 600, y: 120, kind: 'student', r: 4 },
  { x: 1056, y: 600, kind: 'project', r: 3.5 },
  { x: 168, y: 620, kind: 'project', r: 3.5 },
  { x: 360, y: 600, kind: 'business', r: 3.5 },
  { x: 936, y: 140, kind: 'student', r: 3.5 },
  { x: 96, y: 300, kind: 'business', r: 3 },
  { x: 1104, y: 340, kind: 'student', r: 3 },
]

/** Order matters: this is the order the city fills in. */
const EDGES: [number, number][] = [
  [0, 1], [0, 2], [1, 2], [0, 3], [1, 4], [3, 5], [4, 6], [3, 7], [4, 8],
  [1, 9], [0, 10], [5, 11], [6, 12], [4, 13], [6, 14], [9, 15],
  [5, 16], [9, 16], [8, 17], [11, 18], [12, 19], [10, 14], [7, 18], [13, 17],
]

const KIND_COLOR: Record<Node['kind'], string> = {
  student: 'var(--color-student)',
  business: 'var(--color-business)',
  project: '#ffffff',
}

const GREY = 'rgba(255,255,255,0.42)'

export default function CityNetwork() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const parallaxRef = useRef<SVGGElement>(null)
  const groupRef = useRef<SVGGElement>(null)
  const t1 = useRef<HTMLDivElement>(null)
  const t2 = useRef<HTMLDivElement>(null)
  const t3 = useRef<HTMLDivElement>(null)
  const introRef = useRef<HTMLDivElement>(null)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const dots = gsap.utils.toArray<SVGCircleElement>('[data-node]')
      const halves = gsap.utils.toArray<SVGLineElement>('[data-half]')

      // Explicit initial state for everything. Nothing is inferred from
      // whatever happened to be on screen at build time.
      halves.forEach((el) => {
        const len = el.getTotalLength ? el.getTotalLength() : 100
        gsap.set(el, { strokeDasharray: len, strokeDashoffset: len })
      })
      gsap.set(dots, { opacity: 0, scale: 0.3, transformOrigin: 'center', fill: GREY })
      gsap.set(dots.slice(0, 3), { opacity: 1, scale: 1, fill: (i: number) => KIND_COLOR[NODES[i].kind] })

      const tl = gsap.timeline({ scrollTrigger: pinned(sectionRef.current, '+=360%') })

      tl.fromTo(
        introRef.current,
        { opacity: 1, y: 0, filter: 'blur(0px)' },
        { opacity: 0, y: -24, filter: 'blur(6px)', ease: EASE.scrub, duration: 0.09, immediateRender: false },
        0
      )

        // 1 — GREY DOTS FIRST. The city is points before it is a network, and
        //     they are all the same anonymous grey at this stage.
        .fromTo(
          dots.slice(3),
          { opacity: 0, scale: 0.3 },
          { opacity: 1, scale: 1, stagger: 0.006, ease: EASE.scrub, duration: 0.18 },
          0.05
        )

        // 2 — LINES EMERGE FROM THE DOTS AND MEET. Each edge is two half-lines,
        //     one growing out of each endpoint toward the midpoint, so a
        //     connection is always something two parties reached toward — never
        //     a line that appears from nowhere.
        .fromTo(
          halves,
          { strokeDashoffset: (_i: number, el: SVGLineElement) => Number(el.dataset.len) },
          {
            strokeDashoffset: 0,
            stagger: { each: 0.004, from: 'start' },
            ease: EASE.scrub,
            duration: 0.2,
          },
          0.22
        )

        // 3 — the network identifies itself: grey resolves into who is who.
        .fromTo(
          dots.slice(3),
          { fill: GREY },
          {
            fill: (i: number) => KIND_COLOR[NODES[i].kind],
            stagger: 0.005,
            ease: EASE.scrub,
            duration: 0.12,
            immediateRender: false,
          },
          0.4
        )

        .fromTo(
          groupRef.current,
          { scale: 1 },
          { scale: 0.9, transformOrigin: '50% 45%', ease: EASE.scrub, duration: 0.14, immediateRender: false },
          0.44
        )

        .fromTo(t1.current, { opacity: 0, y: 22, filter: 'blur(8px)' }, { opacity: 1, y: 0, filter: 'blur(0px)', ease: EASE.scrub, duration: 0.07 }, 0.52)
        .fromTo(t1.current, { opacity: 1, y: 0, filter: 'blur(0px)' }, { opacity: 0, y: -22, filter: 'blur(8px)', ease: EASE.scrub, duration: 0.06, immediateRender: false }, 0.61)
        .fromTo(t2.current, { opacity: 0, y: 22, filter: 'blur(8px)' }, { opacity: 1, y: 0, filter: 'blur(0px)', ease: EASE.scrub, duration: 0.07 }, 0.67)
        .fromTo(t2.current, { opacity: 1, y: 0, filter: 'blur(0px)' }, { opacity: 0, y: -22, filter: 'blur(8px)', ease: EASE.scrub, duration: 0.06, immediateRender: false }, 0.76)
        .fromTo(t3.current, { opacity: 0, y: 22, filter: 'blur(8px)' }, { opacity: 1, y: 0, filter: 'blur(0px)', ease: EASE.scrub, duration: 0.07 }, 0.82)

        // 4 — push in to the single connection the whole site is about.
        .fromTo(
          groupRef.current,
          { scale: 0.9 },
          { scale: 2.4, transformOrigin: '54% 45%', ease: EASE.scrub, duration: 0.14, immediateRender: false },
          0.87
        )
        .fromTo(
          dots.filter((_, i) => i !== 0 && i !== 1),
          { opacity: 1 },
          { opacity: 0, ease: EASE.scrub, duration: 0.12, immediateRender: false },
          0.87
        )
        .fromTo(halves, { opacity: 1 }, { opacity: 0, ease: EASE.scrub, duration: 0.12, immediateRender: false }, 0.87)
        .fromTo(
          t3.current,
          { opacity: 1, y: 0, filter: 'blur(0px)' },
          { opacity: 0, y: -22, filter: 'blur(8px)', ease: EASE.scrub, duration: 0.08, immediateRender: false },
          0.91
        )
    }, sectionRef)

    const stop = pointerParallax(parallaxRef.current, { strength: 18 })

    return () => {
      ctx.revert()
      stop()
    }
  }, [])

  return (
    <section ref={sectionRef} className="relative h-screen overflow-hidden bg-graphite-dim text-paper">
      <svg viewBox="0 0 1200 700" className="absolute inset-0 h-full w-full" preserveAspectRatio="xMidYMid slice">
        <g ref={parallaxRef}>
          <g ref={groupRef}>
            {EDGES.map(([a, b], i) => {
              const mx = (NODES[a].x + NODES[b].x) / 2
              const my = (NODES[a].y + NODES[b].y) / 2
              const len = Math.hypot(NODES[b].x - NODES[a].x, NODES[b].y - NODES[a].y) / 2
              return (
                <g key={i}>
                  <line
                    data-half
                    data-len={len}
                    x1={NODES[a].x}
                    y1={NODES[a].y}
                    x2={mx}
                    y2={my}
                    stroke={GREY}
                    strokeWidth="1"
                    strokeLinecap="round"
                  />
                  <line
                    data-half
                    data-len={len}
                    x1={NODES[b].x}
                    y1={NODES[b].y}
                    x2={mx}
                    y2={my}
                    stroke={GREY}
                    strokeWidth="1"
                    strokeLinecap="round"
                  />
                </g>
              )
            })}

            {NODES.map((n, i) => (
              <circle
                key={i}
                data-node
                cx={n.x}
                cy={n.y}
                r={n.r}
                fill={GREY}
                style={{ transformOrigin: `${n.x}px ${n.y}px` }}
              />
            ))}
          </g>
        </g>
      </svg>

      <div
        ref={introRef}
        className="pointer-events-none absolute left-1/2 top-1/2 flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-2 text-center"
      >
        <div className="flex gap-12 text-[15px] font-medium uppercase md:text-[30px]">
          <span className="text-student-soft">Talent</span>
          <span className="text-business-soft">Business</span>
          <span className="text-white/80">Project</span>
        </div>
        <p className="mt-3 max-w-sm text-lg text-white/50">One connection at a time — this is how the city fills in.</p>
      </div>

      <div className="pointer-events-none absolute inset-0 flex items-center justify-center px-6 text-center">
        <div ref={t1} className="absolute font-display text-4xl font-semibold uppercase leading-tight tracking-tight text-white opacity-0 md:text-6xl">
          Your city is
          <br />
          full of <span className="text-student-soft">talent.</span>
        </div>
        <div ref={t2} className="absolute font-display text-4xl font-semibold uppercase leading-tight tracking-tight text-white opacity-0 md:text-6xl">
          Your city is
          <br />
          full of <span className="text-business-soft">needs.</span>
        </div>
        <div ref={t3} className="absolute font-display text-4xl font-semibold uppercase leading-tight tracking-tight text-white opacity-0 md:text-6xl">
          We connect them.
        </div>
      </div>
    </section>
  )
}

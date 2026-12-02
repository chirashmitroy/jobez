import { useEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { prefersReducedMotion } from '@/lib/motion'

/**
 * The hero backdrop: a drifting constellation mesh.
 *
 * It states the product's thesis before a word is read — scattered points that
 * only become a network once they find each other. The same dots-first,
 * lines-second order is used in CityNetwork, so the two network moments read as
 * one idea at two scales.
 */

type P = { x: number; y: number; vx: number; vy: number; r: number; accent: 0 | 1 | 2; seed: number }

const COUNT = 60
const LINK_DIST = 0.1
const CURSOR_DIST = 200

/** mulberry32 — an LCG correlates consecutive draws and banded the mesh. */
function rng(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export default function HeroField() {
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const { gsap } = ensureGsap()
    const reduced = prefersReducedMotion()

    let w = 0
    let h = 0
    let diag = 1
    let raf = 0
    let running = true

    const pts: P[] = []
    const rand = rng(20260823)
    for (let i = 0; i < COUNT; i++) {
      const roll = rand()
      pts.push({
        x: rand(),
        y: rand(),
        vx: (rand() - 0.5) * 0.00007,
        vy: (rand() - 0.5) * 0.00007,
        r: 1.1 + rand() * 1.7,
        accent: roll > 0.93 ? 1 : roll > 0.87 ? 2 : 0,
        seed: rand() * 1000,
      })
    }

    const build = { v: 0 }
    const pointer = { x: -9999, y: -9999, ex: -9999, ey: -9999 }

    function resize() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const rect = canvas!.getBoundingClientRect()
      w = rect.width
      h = rect.height
      diag = Math.hypot(w, h)
      canvas!.width = Math.round(w * dpr)
      canvas!.height = Math.round(h * dpr)
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    function draw(t: number) {
      ctx!.clearRect(0, 0, w, h)

      const b = build.v
      const dotPhase = Math.min(1, b / 0.45)
      const linePhase = Math.max(0, (b - 0.4) / 0.6)

      pointer.ex += (pointer.x - pointer.ex) * 0.08
      pointer.ey += (pointer.y - pointer.ey) * 0.08

      const px: number[] = []
      const py: number[] = []

      for (let i = 0; i < pts.length; i++) {
        const p = pts[i]
        if (!reduced) {
          p.x += p.vx
          p.y += p.vy
          if (p.x < 0.02 || p.x > 0.98) p.vx *= -1
          if (p.y < 0.02 || p.y > 0.98) p.vy *= -1
        }
        let sx = p.x * w
        let sy = p.y * h
        if (!reduced) {
          sx += Math.sin(t * 0.00016 + p.seed) * 7
          sy += Math.cos(t * 0.00013 + p.seed) * 7
        }
        const dx = pointer.ex - sx
        const dy = pointer.ey - sy
        const d = Math.hypot(dx, dy)
        if (d < CURSOR_DIST) {
          const pull = (1 - d / CURSOR_DIST) ** 2 * 16
          sx += (dx / (d || 1)) * pull
          sy += (dy / (d || 1)) * pull
        }
        px[i] = sx
        py[i] = sy
      }

      if (linePhase > 0) {
        const max = LINK_DIST * diag
        ctx!.lineWidth = 1
        for (let i = 0; i < pts.length; i++) {
          for (let j = i + 1; j < pts.length; j++) {
            const dx = px[i] - px[j]
            const dy = py[i] - py[j]
            const d = Math.hypot(dx, dy)
            if (d > max) continue
            const closeness = 1 - d / max
            const mx = (px[i] + px[j]) / 2
            const my = (py[i] + py[j]) / 2
            const near = Math.max(0, 1 - Math.hypot(pointer.ex - mx, pointer.ey - my) / 260)
            const a = closeness * 0.4 * linePhase
            ctx!.strokeStyle =
              near > 0.02
                ? `rgba(36, 82, 232, ${a * 0.5 + near * closeness * 0.4})`
                : `rgba(17, 17, 17, ${a})`
            ctx!.beginPath()
            ctx!.moveTo(px[i], py[i])
            ctx!.lineTo(px[j], py[j])
            ctx!.stroke()
          }
        }
      }

      for (let i = 0; i < pts.length; i++) {
        const p = pts[i]
        const appear = Math.min(1, Math.max(0, dotPhase * pts.length - i))
        if (appear <= 0) continue
        const near = Math.max(0, 1 - Math.hypot(pointer.ex - px[i], pointer.ey - py[i]) / CURSOR_DIST)
        ctx!.beginPath()
        ctx!.arc(px[i], py[i], (p.r + near * 1.4) * appear, 0, Math.PI * 2)
        ctx!.fillStyle =
          p.accent === 1
            ? `rgba(36, 82, 232, ${0.7 * appear})`
            : p.accent === 2
              ? `rgba(190, 150, 25, ${0.75 * appear})`
              : `rgba(17, 17, 17, ${(0.34 + near * 0.3) * appear})`
        ctx!.fill()
      }
    }

    function loop(t: number) {
      if (running) draw(t)
      raf = requestAnimationFrame(loop)
    }

    resize()
    gsap.to(build, { v: 1, duration: reduced ? 0 : 3.2, ease: 'power2.inOut', delay: reduced ? 0 : 0.2 })
    raf = requestAnimationFrame(loop)

    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect()
      pointer.x = e.clientX - rect.left
      pointer.y = e.clientY - rect.top
    }
    const onLeave = () => {
      pointer.x = -9999
      pointer.y = -9999
    }
    const onResize = () => resize()
    const onVisibility = () => {
      running = !document.hidden
    }
    const io = new IntersectionObserver(([e]) => {
      running = e.isIntersecting && !document.hidden
    })
    io.observe(canvas)

    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerleave', onLeave)
    window.addEventListener('resize', onResize)
    document.addEventListener('visibilitychange', onVisibility)

    return () => {
      cancelAnimationFrame(raf)
      io.disconnect()
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerleave', onLeave)
      window.removeEventListener('resize', onResize)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [])

  return <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" aria-hidden="true" />
}

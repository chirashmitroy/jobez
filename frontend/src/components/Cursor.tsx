import { useEffect, useRef } from 'react'
import { ensureGsap } from '@/lib/gsap'
import { EASE } from '@/lib/motion'

/**
 * A two-part cursor: a dot that tracks precisely, and a ring that trails behind
 * it. The lag between them is the whole personality — it gives the pointer
 * weight that matches the site's easing.
 *
 * There are no text labels. They were overlapping card copy and reading as part
 * of the page rather than as the pointer; a ring that changes size says the same
 * thing without competing with the content.
 *
 * States come from markup:
 *   data-cursor="view"  → larger ring, for cards
 *   data-cursor="drag"  → widest ring, for the horizontal galleries
 *   data-cursor="none"  → opt out
 * Anchors and buttons get the link state automatically.
 */
export default function Cursor() {
  const layerRef = useRef<HTMLDivElement>(null)
  const ringRef = useRef<HTMLDivElement>(null)
  const dotRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const fine = window.matchMedia('(pointer: fine)')
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)')
    if (!fine.matches || reduced.matches) return

    const { gsap } = ensureGsap()
    const layer = layerRef.current!
    const ring = ringRef.current!
    const dot = dotRef.current!

    document.documentElement.classList.add('has-custom-cursor')

    const dotX = gsap.quickTo(dot, 'x', { duration: 0.1, ease: 'power3.out' })
    const dotY = gsap.quickTo(dot, 'y', { duration: 0.1, ease: 'power3.out' })
    const ringX = gsap.quickTo(ring, 'x', { duration: 0.5, ease: 'power3.out' })
    const ringY = gsap.quickTo(ring, 'y', { duration: 0.5, ease: 'power3.out' })

    gsap.set(layer, { opacity: 0 })

    let visible = false
    let state = ''

    const setState = (next: string) => {
      if (next === state) return
      state = next
      const scale = next === 'drag' ? 2 : next === 'view' ? 1.7 : next === 'link' ? 1.45 : 1
      gsap.to(ring, { scale, opacity: next ? 0.85 : 1, duration: 0.45, ease: EASE.out })
      gsap.to(dot, { scale: next ? 0 : 1, duration: 0.3, ease: EASE.out })
    }

    const onMove = (e: PointerEvent) => {
      if (!visible) {
        visible = true
        gsap.set([ring, dot], { x: e.clientX, y: e.clientY })
        gsap.to(layer, { opacity: 1, duration: 0.4, ease: EASE.out })
      }
      dotX(e.clientX)
      dotY(e.clientY)
      ringX(e.clientX)
      ringY(e.clientY)

      const hit = (e.target as Element | null)?.closest?.('[data-cursor], a, button, input, textarea, select')
      if (!hit) return setState('')
      const explicit = hit.getAttribute('data-cursor')
      if (explicit === 'drag') return setState('drag')
      if (explicit === 'view') return setState('view')
      if (explicit === 'none') return setState('')
      return setState('link')
    }

    const onDown = () => gsap.to(ring, { scale: '-=0.22', duration: 0.2, ease: EASE.out })
    const onUp = () => gsap.to(ring, { scale: '+=0.22', duration: 0.3, ease: EASE.out })
    const onLeave = () => {
      visible = false
      gsap.to(layer, { opacity: 0, duration: 0.3, ease: EASE.out })
    }

    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerdown', onDown)
    window.addEventListener('pointerup', onUp)
    document.addEventListener('pointerleave', onLeave)

    return () => {
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerdown', onDown)
      window.removeEventListener('pointerup', onUp)
      document.removeEventListener('pointerleave', onLeave)
      document.documentElement.classList.remove('has-custom-cursor')
    }
  }, [])

  return (
    <div ref={layerRef} className="cursor-layer" aria-hidden="true">
      <div ref={ringRef} className="cursor-ring" />
      <div ref={dotRef} className="cursor-dot" />
    </div>
  )
}

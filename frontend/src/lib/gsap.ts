import gsap from 'gsap'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { ScrollToPlugin } from 'gsap/ScrollToPlugin'

let registered = false

export function ensureGsap() {
  if (!registered) {
    gsap.registerPlugin(ScrollTrigger, ScrollToPlugin)
    registered = true

    if (typeof window !== 'undefined') {
      // Reload consistency. The browser restores the old scroll position AFTER
      // React mounts, so pinned sections get measured at 0 and the page then
      // jumps into the middle of them. We own restoration instead.
      if ('scrollRestoration' in window.history) {
        window.history.scrollRestoration = 'manual'
      }

      const initialRefresh = () => {
        window.scrollTo(0, 0)
        ScrollTrigger.refresh()
      }
      if (document.readyState === 'complete') initialRefresh()
      else window.addEventListener('load', initialRefresh)

      // Refresh on any viewport change — including height, because opening
      // devtools changes height only and left every pin measured against a
      // viewport that no longer exists. Debounced, and skipped on touch where
      // the URL bar changes height constantly.
      const coarse = window.matchMedia('(pointer: coarse)').matches
      let lastW = window.innerWidth
      let lastH = window.innerHeight
      let t: number | undefined
      window.addEventListener('resize', () => {
        const wChanged = window.innerWidth !== lastW
        const hChanged = window.innerHeight !== lastH
        if (!wChanged && !hChanged) return
        if (coarse && !wChanged) return
        lastW = window.innerWidth
        lastH = window.innerHeight
        window.clearTimeout(t)
        t = window.setTimeout(() => ScrollTrigger.refresh(), 200)
      })
    }

    ScrollTrigger.config({ ignoreMobileResize: true })

    // Fonts arriving after layout is measured is a classic cause of wrong pin
    // distances, especially for the horizontal galleries.
    if (typeof document !== 'undefined' && 'fonts' in document) {
      document.fonts.ready.then(() => ScrollTrigger.refresh())
    }

    // Deliberately NO global `overwrite`: inside a scrubbed timeline several
    // tweens legitimately share a property at different times, and a global
    // overwrite lets a later one kill an earlier one mid-flight.
    gsap.defaults({ ease: 'power3.out', duration: 0.9 })
  }

  return { gsap, ScrollTrigger }
}

export function smoothScrollTo(hash: string, offsetY = 72) {
  if (typeof document === 'undefined') return
  const el = document.querySelector(hash)
  if (!el) return
  const { gsap } = ensureGsap()

  const y = Math.max(0, (el as HTMLElement).getBoundingClientRect().top + window.scrollY - offsetY)

  // Route the anchor jump through the smoothing layer so it can't fight it.
  import('./smoothScroll').then(({ isSmoothScrollActive, setScrollTarget, syncScroll }) => {
    if (isSmoothScrollActive()) {
      const proxy = { y: window.scrollY }
      gsap.to(proxy, {
        y,
        duration: 1.4,
        ease: 'power2.inOut',
        overwrite: true,
        onUpdate: () => setScrollTarget(proxy.y),
        onComplete: () => syncScroll(y),
      })
    } else {
      gsap.to(window, { duration: 1.4, scrollTo: { y, autoKill: true }, ease: 'power2.inOut', overwrite: true })
    }
  })
}

export { gsap, ScrollTrigger }

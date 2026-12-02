import { ensureGsap } from './gsap'

/**
 * Smooth scrolling for precise pointers.
 *
 * This is the fix for "not smooth at all / laggy". A Windows mouse wheel emits
 * roughly 100px jumps per notch and the browser applies each one instantly.
 * Any scrubbed timeline is then interpolating between discrete jumps, which
 * reads as stepping no matter how the easing is tuned — and raising `scrub`
 * only trades stepping for lag.
 *
 * So we treat wheel input as a *target* and ease the real scroll position
 * toward it on GSAP's ticker. Scroll position becomes continuous, and every
 * scrubbed animation downstream becomes continuous with it.
 *
 * Touch already scrolls continuously and is left alone.
 */

let target = 0
let current = 0
let active = false

const LERP = 0.10
const WHEEL_MULT = 0.1
const KEY_STEP = 50

function maxScroll() {
  return Math.max(0, document.documentElement.scrollHeight - window.innerHeight)
}

/** Adopt the page's real position, e.g. after a refresh or a scrollbar drag. */
export function syncScroll(y = window.scrollY) {
  target = y
  current = y
}

/** Move the target directly — used by anchor navigation. */
export function setScrollTarget(y: number) {
  target = Math.max(0, Math.min(y, maxScroll()))
}

export function isSmoothScrollActive() {
  return active
}

export function initSmoothScroll() {
  if (typeof window === 'undefined') return () => {}
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return () => {}
  if (!window.matchMedia('(pointer: fine)').matches) return () => {}

  const { gsap, ScrollTrigger } = ensureGsap()

  active = true
  syncScroll()

    const onWheel = (e: WheelEvent) => {
    if (e.ctrlKey) return // pinch-zoom
    e.preventDefault()
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? window.innerHeight : 1

    // Inside a pinned gallery, a horizontal trackpad swipe should move the
    // cards. They're positioned by page scroll, so feeding deltaX into the
    // same target is all that's required — no separate scroll container, and
    // the gallery stays a pure function of scroll position.
    const inGallery = (e.target as Element | null)?.closest?.('[data-hscroll]')
    const delta = inGallery && Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY

    target = Math.max(0, Math.min(target + delta * unit * WHEEL_MULT, maxScroll()))
  }

  const onKey = (e: KeyboardEvent) => {
    const el = document.activeElement
    if (el && /INPUT|TEXTAREA|SELECT/.test(el.tagName)) return
    let d = 0
    if (e.key === 'ArrowDown') d = KEY_STEP
    else if (e.key === 'ArrowUp') d = -KEY_STEP
    else if (e.key === 'PageDown' || (e.key === ' ' && !e.shiftKey)) d = window.innerHeight * 0.85
    else if (e.key === 'PageUp' || (e.key === ' ' && e.shiftKey)) d = -window.innerHeight * 0.85
    else if (e.key === 'Home') {
      e.preventDefault()
      target = 0
      return
    } else if (e.key === 'End') {
      e.preventDefault()
      target = maxScroll()
      return
    } else return
    e.preventDefault()
    target = Math.max(0, Math.min(target + d, maxScroll()))
  }

  const onScroll = () => {
    // If the page is where we put it, it was us. Comparing positions is
    // reliable; a flag set around window.scrollTo() is not, because the event
    // arrives after the flag is cleared.
    if (Math.abs(window.scrollY - current) < 2) return
    syncScroll()
  }

  const tick = () => {
    const diff = target - current
    if (Math.abs(diff) < 0.08) {
      current = target
      return
    }
    current += diff * LERP
    window.scrollTo(0, current)
    ScrollTrigger.update() // same frame — removes a frame of lag
  }

  const onRefresh = () => syncScroll()

  window.addEventListener('wheel', onWheel, { passive: false })
  window.addEventListener('keydown', onKey)
  window.addEventListener('scroll', onScroll, { passive: true })
  gsap.ticker.add(tick)
  ScrollTrigger.addEventListener('refresh', onRefresh)

  return () => {
    active = false
    window.removeEventListener('wheel', onWheel)
    window.removeEventListener('keydown', onKey)
    window.removeEventListener('scroll', onScroll)
    gsap.ticker.remove(tick)
    ScrollTrigger.removeEventListener('refresh', onRefresh)
  }
}

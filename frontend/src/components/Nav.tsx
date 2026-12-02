import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Menu, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ensureGsap, smoothScrollTo } from '@/lib/gsap'

const LINKS = [
  { label: 'How It Works', href: '#how-it-works' },
  { label: 'For Talent', href: '#for-students' },
  { label: 'For Businesses', href: '#for-businesses' },
  { label: 'Why Us', href: '#reputation' },
]

export default function Nav() {
  const [scrolled, setScrolled] = useState(false)
  const [open, setOpen] = useState(false)
  const [activeHref, setActiveHref] = useState<string | null>(null)
  const progressRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useLayoutEffect(() => {
    const { gsap, ScrollTrigger } = ensureGsap()

    // One read-out of where you are in the whole document. Every section is
    // scrubbed off the same scroll position, and this is that position made
    // visible.
    const progress = ScrollTrigger.create({
      start: 0,
      end: 'max',
      onUpdate: (self) => {
        if (progressRef.current) gsap.set(progressRef.current, { scaleX: self.progress })
      },
    })

    const spies = LINKS.map((l) =>
      ScrollTrigger.create({
        trigger: l.href,
        start: 'top 45%',
        end: 'bottom 45%',
        onToggle: (self) => self.isActive && setActiveHref(l.href),
      })
    )

    return () => {
      progress.kill()
      spies.forEach((s) => s.kill())
    }
  }, [])

  function scrollToAnchor(e: React.MouseEvent<HTMLAnchorElement>, href: string) {
    if (!href.startsWith('#') || href === '#') return
    e.preventDefault()
    smoothScrollTo(href)
    setOpen(false)
  }

  return (
    <header
      className={cn(
        'fixed top-0 z-[100] w-full border-b transition-all duration-500',
        scrolled ? 'border-line bg-paper/85 py-3 backdrop-blur-md' : 'border-transparent bg-paper/0 py-5'
      )}
    >
      <div className="mx-auto flex max-w-[1440px] items-center justify-between px-6 md:px-12">
        <a
          href="#top"
          onClick={(e) => scrollToAnchor(e, '#top')}
          className="font-display text-[19px] font-semibold tracking-tight text-ink"
        >
          JOBEZ
        </a>

        <nav className="hidden items-center gap-8 md:flex">
          {LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              onClick={(e) => scrollToAnchor(e, l.href)}
              className={cn(
                'group relative text-[13px] font-medium transition-colors duration-500',
                activeHref === l.href ? 'text-ink' : 'text-ink-soft hover:text-ink'
              )}
            >
              {l.label}
              <span
                className={cn(
                  'absolute -bottom-1 left-0 h-px w-full origin-left bg-ink transition-transform duration-500 ease-out',
                  activeHref === l.href ? 'scale-x-100' : 'scale-x-0 group-hover:scale-x-100'
                )}
              />
            </a>
          ))}
        </nav>

        <div className="hidden items-center gap-5 md:flex">
          <a
            href="/app/login"
            className="text-[13px] font-medium text-ink-soft transition-colors hover:text-ink"
          >
            Login
          </a>
          <a
            href="/app"
            className="rounded-md bg-ink px-5 py-2.5 text-[13px] font-medium text-paper transition-colors hover:bg-student"
          >
            Get Started
          </a>
        </div>

        <button
          aria-label={open ? 'Close menu' : 'Open menu'}
          className="text-ink md:hidden"
          onClick={() => setOpen((v) => !v)}
        >
          {open ? <X size={22} /> : <Menu size={22} />}
        </button>
      </div>

      <div
        ref={progressRef}
        className="absolute inset-x-0 bottom-0 h-px origin-left bg-gradient-to-r from-student to-business"
        style={{ transform: 'scaleX(0)' }}
      />

      {open && (
        <div className="border-t border-line bg-paper md:hidden">
          <div className="flex flex-col gap-1 px-6 py-4">
            {LINKS.map((l) => (
              <a
                key={l.href}
                href={l.href}
                onClick={(e) => scrollToAnchor(e, l.href)}
                className="py-2.5 text-sm font-medium text-ink-soft"
              >
                {l.label}
              </a>
            ))}
            <a
              href="/app"
              className="mt-2 rounded-md bg-ink px-5 py-3 text-center text-sm font-medium text-paper"
            >
              Get Started
            </a>
          </div>
        </div>
      )}
    </header>
  )
}

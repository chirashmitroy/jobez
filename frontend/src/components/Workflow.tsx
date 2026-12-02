import { useLayoutEffect, useRef, useState } from 'react'
import { Check, MessageCircle, Loader2, FileCheck2, PartyPopper } from 'lucide-react'
import { ensureGsap } from '@/lib/gsap'
import { activeIndex, pinned, sequencePanels } from '@/lib/motion'

const STAGES = [
  { key: 'MATCHED', icon: Check },
  { key: 'DISCUSSION', icon: MessageCircle },
  { key: 'IN PROGRESS', icon: Loader2 },
  { key: 'SUBMITTED', icon: FileCheck2 },
  { key: 'COMPLETED', icon: PartyPopper },
]

export default function Workflow() {
  const sectionRef = useRef<HTMLDivElement>(null)
  const panelRefs = useRef<HTMLDivElement[]>([])
  const railRef = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState(0)

  useLayoutEffect(() => {
    const { gsap } = ensureGsap()

    const ctx = gsap.context(() => {
      const n = STAGES.length
      let current = -1

      const tl = gsap.timeline({
        scrollTrigger: pinned(sectionRef.current, '+=320%', {
          onUpdate: (self) => {
            const i = activeIndex(self.progress, n)
            if (i !== current) {
              current = i
              setActive(i)
            }
            if (railRef.current) gsap.set(railRef.current, { scaleX: self.progress })
          },
        }),
      })

      sequencePanels(tl, panelRefs.current.slice(0, n), { y: 22 })
    }, sectionRef)

    return () => ctx.revert()
  }, [])

  return (
    <section id="workflow" ref={sectionRef} className="relative h-screen overflow-hidden bg-paper-dim">
      <div className="mx-auto flex h-full max-w-[1440px] flex-col justify-center px-6 md:px-12">
        <div className="mb-10 text-center">
          <span className="mb-3 block text-xs font-medium uppercase tracking-[0.2em] text-ink-soft">The work</span>
          <h2 className="font-display text-3xl font-semibold uppercase tracking-tight text-ink md:text-5xl">
            One project. One thread.
          </h2>
        </div>

        <div className="relative mx-auto mb-10 w-full max-w-xl">
          {/* The rail is inset by half a node so it starts and ends at the
              centre of the first and last circles instead of overshooting
              past them into empty space. */}
          <div className="absolute left-[18px] right-[18px] top-[18px] h-px bg-line" />
          <div
            ref={railRef}
            className="absolute left-[18px] right-[18px] top-[18px] h-px origin-left bg-ink"
            style={{ transform: 'scaleX(0)' }}
          />

          <div className="relative flex items-start justify-between">
            {STAGES.map((s, i) => (
              <div
                key={s.key}
                className={`flex flex-col items-center gap-2 transition-opacity duration-500 ${
                  i <= active ? 'opacity-100' : 'opacity-80'
                }`}
              >
                <div
                  className={`flex h-9 w-9 items-center justify-center rounded-full border transition-colors duration-500 ${
                    i <= active ? 'border-ink bg-ink' : 'border-line bg-white'
                  }`}
                >
                  <s.icon size={14} className={i <= active ? 'text-paper' : 'text-ink'} />
                </div>
                <span className="hidden text-[9px] font-medium uppercase tracking-wide text-ink-soft md:block">
                  {s.key}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="relative mx-auto h-72 w-full max-w-xl">
          <div
            ref={(el) => {
              if (el) panelRefs.current[0] = el
            }}
            className="absolute inset-0 flex items-center justify-between border border-line bg-white p-8"
          >
            <div>
              <p className="text-[10px] font-medium uppercase tracking-wide text-business-ink">Café Website</p>
              <p className="font-display text-xl font-semibold text-ink">Brew Corner Café</p>
            </div>
            <div className="h-px w-12 bg-line" />
            <div className="text-right">
              <p className="text-[10px] font-medium uppercase tracking-wide text-student">Rahul Sharma</p>
              <p className="font-display text-xl font-semibold text-ink">UI/UX Designer</p>
            </div>
          </div>

          <div
            ref={(el) => {
              if (el) panelRefs.current[1] = el
            }}
            className="absolute inset-0 flex flex-col justify-end gap-3 border border-line bg-white p-8 opacity-0"
          >
            <div className="max-w-[70%] rounded-lg rounded-bl-none bg-paper-dim px-4 py-2.5 text-sm text-ink">
              Could we get the menu page done first?
            </div>
            <div className="ml-auto max-w-[70%] rounded-lg rounded-br-none bg-student px-4 py-2.5 text-sm text-white">
              On it — draft by Thursday.
            </div>
          </div>

          <div
            ref={(el) => {
              if (el) panelRefs.current[2] = el
            }}
            className="absolute inset-0 flex flex-col justify-center gap-4 border border-line bg-white p-8 opacity-0"
          >
            <p className="text-[10px] font-medium uppercase tracking-wide text-ink-soft">Build in progress</p>
            <div className="h-2.5 w-full rounded-full bg-paper-dim">
              <div className="h-full w-2/3 rounded-full bg-business" />
            </div>
            <p className="text-sm text-ink-soft">Homepage, menu and reservations — 2 of 3 pages done.</p>
          </div>

          <div
            ref={(el) => {
              if (el) panelRefs.current[3] = el
            }}
            className="absolute inset-0 flex flex-col justify-center gap-4 border border-line bg-white p-8 opacity-0"
          >
            <p className="text-[10px] font-medium uppercase tracking-wide text-ink-soft">Deliverables submitted</p>
            {['Homepage.figma', 'Menu-page.figma', 'Reservation-flow.zip'].map((f) => (
              <div key={f} className="flex items-center justify-between border-b border-line pb-2 text-sm text-ink">
                <span>{f}</span>
                <FileCheck2 size={14} className="text-student" />
              </div>
            ))}
          </div>

          <div
            ref={(el) => {
              if (el) panelRefs.current[4] = el
            }}
            className="absolute inset-0 flex flex-col items-center justify-center gap-3 border border-line bg-ink p-8 text-center opacity-0"
          >
            <PartyPopper size={22} className="text-business" />
            <p className="font-display text-2xl font-semibold text-white">Project completed</p>
            <p className="text-sm text-white/60">Paid out · rated 5.0 · added to portfolio</p>
          </div>
        </div>
      </div>
    </section>
  )
}

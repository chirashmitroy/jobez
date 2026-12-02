import { useState } from 'react'
import HorizontalGallery from './HorizontalGallery'

/**
 * A screenshot panel.
 *
 * If the file is missing the browser would otherwise draw its broken-image
 * icon, which reads as a bug rather than as absent artwork. Falling back to a
 * plain labelled panel keeps the gallery looking deliberate while the real
 * shots are dropped into `public/ProjectShowcaseImg/`.
 */
function Shot({ src, alt }: { src: string; alt: string }) {
  const [failed, setFailed] = useState(false)

  if (failed) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-white/[0.04]">
        <span className="font-display text-[11px] uppercase tracking-[0.2em] text-white/30">{alt}</span>
      </div>
    )
  }

  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
      className="h-full w-full object-cover"
    />
  )
}

const ITEMS = [
  { title: 'Websites', visual: <Shot src="/ProjectShowcaseImg/web.png" alt="Website project" /> },
  { title: 'UI / UX', visual: <Shot src="/ProjectShowcaseImg/uiux.png" alt="UI/UX project" /> },
  { title: 'Video', visual: <Shot src="/ProjectShowcaseImg/video.png" alt="Video project" /> },
  { title: 'Branding', visual: <Shot src="/ProjectShowcaseImg/branding.png" alt="Branding project" /> },
  { title: 'Social', visual: <Shot src="/ProjectShowcaseImg/social.png" alt="Social campaign" /> },
  { title: 'AI', visual: <Shot src="/ProjectShowcaseImg/ai.png" alt="AI project" /> },
  { title: 'Automation', visual: <Shot src="/ProjectShowcaseImg/automation.png" alt="Automation project" /> },
]

export default function ProjectShowcase() {
  return (
    <HorizontalGallery
      dark
      header={
        <div>
          <span className="mb-4 block text-xs font-medium uppercase tracking-[0.2em] text-white/50">The range</span>
          <h2 className="font-display text-4xl font-semibold uppercase leading-[0.95] tracking-tight text-white md:text-6xl">
            What can get done?
          </h2>
        </div>
      }
    >
      {ITEMS.map((it) => (
        <div
          key={it.title}
          data-cursor="view"
          className="group relative flex h-[64vh] w-[74vw] shrink-0 snap-start flex-col overflow-hidden border border-white/10 transition-transform duration-700 ease-out hover:-translate-y-2 md:h-[60vh] md:w-[36vw]"
        >
          <div className="flex-1 overflow-hidden">
            <div className="h-full w-full transition-transform duration-700 ease-out group-hover:scale-[1.04]">
              {it.visual}
            </div>
          </div>
          <div className="flex items-center justify-between border-t border-white/10 bg-graphite-dim px-5 py-4">
            <span className="font-display text-lg font-semibold uppercase tracking-tight text-white">{it.title}</span>
            <span className="text-[10px] uppercase tracking-widest text-white/40">Category</span>
          </div>
        </div>
      ))}
    </HorizontalGallery>
  )
}

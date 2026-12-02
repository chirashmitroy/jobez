import HorizontalGallery from './HorizontalGallery'

function Shot({ src, alt }: { src: string; alt: string }) {
  return (
    <img
      src={src}
      alt={alt}
      loading="lazy"
      decoding="async"
      // `cover` because the shots are 3:2 and the card panel is wider than it
      // is tall — `contain` would letterbox them against the card background.
      className="h-full w-full object-cover"
    />
  )
}

const PROJECTS = [
  {
    n: '01',
    tag: 'Local · Food & Bev',
    title: 'Café Website',
    detail: 'Brew Corner Café — full menu, ordering, reservations',
    price: '₹5,000 – 8,000',
    time: '4–6 days',
    visual: <Shot src="/BusinessNeedsImg/Brew Corner Coffee Landing Page.png" alt="Café Website" />,
    width: 'w-[74vw] md:w-[34vw]',
  },
  {
    n: '02',
    tag: 'Retail',
    title: 'Social Campaign',
    detail: 'Boutique store — reels, stories, launch content',
    price: '₹3,000 – 4,500',
    time: '1 week',
    visual: <Shot src="/BusinessNeedsImg/Loom Campaigns That Connect.png" alt="Social Campaign" />,
    width: 'w-[74vw] md:w-[34vw]',
  },
  {
    n: '03',
    tag: 'F&B / Manufacturing',
    title: 'Branding',
    detail: 'Kiln Studio — identity, packaging, menu system',
    price: '₹7,500',
    time: '5 days',
    visual: <Shot src="/BusinessNeedsImg/Minimal Kiln Studio Branding Landing Page.png" alt="Branding" />,
    width: 'w-[74vw] md:w-[34vw]',
  },
  {
    n: '04',
    tag: 'Video Marketing',
    title: 'Video Campaign',
    detail: 'Studio Loom — cinematic promo edit',
    price: '₹4,000',
    time: '3 days',
    visual: <Shot src="/BusinessNeedsImg/Cinematic Video Production Landing Page.png" alt="Video Campaign" />,
    width: 'w-[74vw] md:w-[34vw]',
  },
  {
    n: '05',
    tag: 'Startup / Ops',
    title: 'AI Automation',
    detail: 'Northgate Traders — inbox + inventory workflows',
    price: '₹9,800',
    time: '1–2 weeks',
    visual: <Shot src="/BusinessNeedsImg/AI Automation Workflow Dashboard.png" alt="AI Automation" />,
    width: 'w-[74vw] md:w-[34vw]',
  },
]

export default function BusinessNeeds() {
  return (
    <HorizontalGallery
      id="business-needs"
      header={
        <div className="flex items-end justify-between gap-6">
          <div>
            <span className="mb-4 block text-xs font-medium uppercase tracking-[0.2em] text-business-ink">
              Demand — 02
            </span>
            <h2 className="font-display text-4xl font-semibold uppercase leading-[0.95] tracking-tight text-ink md:text-6xl">
              And businesses
              <br />
              need them.
            </h2>
          </div>
          <p className="hidden max-w-[220px] text-sm text-ink-soft md:block">
            Scroll to move through real briefs currently open in Ahmedabad, Surat and Vadodara.
          </p>
        </div>
      }
    >
      {PROJECTS.map((p) => (
        <article
          key={p.n}
          data-cursor="view"
          className={`group flex h-[66vh] shrink-0 snap-start flex-col border border-line bg-white transition-transform duration-700 ease-out hover:-translate-y-2 ${p.width}`}
        >
          <div className="h-[64%] w-full overflow-hidden border-b border-line">
            <div className="h-full w-full transition-transform duration-700 ease-out group-hover:scale-[1.04]">
              {p.visual}
            </div>
          </div>
          <div className="flex flex-1 flex-col justify-between p-6">
            <div>
              <div className="mb-3 flex items-center justify-between">
                <span className="font-display text-2xl font-semibold text-line transition-colors duration-500 group-hover:text-business">
                  {p.n}
                </span>
                <span className="text-[10px] font-medium uppercase tracking-[0.14em] text-business-ink">{p.tag}</span>
              </div>
              <h3 className="mb-2 font-display text-2xl font-semibold text-ink">{p.title}</h3>
              <p className="text-sm text-ink-soft">{p.detail}</p>
            </div>
            <div className="mt-4 flex items-center justify-between border-t border-line pt-4 text-sm">
              <span className="font-medium text-ink">{p.price}</span>
              <span className="text-ink-soft">{p.time}</span>
            </div>
          </div>
        </article>
      ))}
    </HorizontalGallery>
  )
}

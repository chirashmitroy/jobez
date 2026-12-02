const COLUMNS = [
  {
    title: 'Platform',
    links: ['How It Works', 'For Talent', 'For Businesses', 'Why Us', 'About', 'Contact'],
  },
  { title: 'Legal', links: ['Privacy', 'Terms'] },
  { title: 'Account', links: ['Login', 'Get Started'] },
]

export default function Footer() {
  return (
    <footer className="bg-ink py-16 text-paper">
      <div className="mx-auto max-w-[1440px] px-6 md:px-12">
        <div className="mb-14 flex flex-col justify-between gap-10 border-b border-white/10 pb-14 md:flex-row">
          <div className="max-w-xs">
            <div className="font-display text-2xl font-semibold uppercase tracking-tight">JobEz</div>
            <p className="mt-3 text-sm text-white/50">
              A city-wide network connecting skilled people with local businesses that need real digital work.
            </p>
            <div className="mt-5 flex gap-1.5">
              <span className="h-1.5 w-8 rounded-full bg-student" />
              <span className="h-1.5 w-8 rounded-full bg-business" />
              <span className="h-1.5 w-8 rounded-full bg-white/20" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-10 sm:grid-cols-3">
            {COLUMNS.map((col) => (
              <div key={col.title}>
                <p className="mb-4 text-[11px] font-medium uppercase tracking-[0.14em] text-white/40">{col.title}</p>
                <ul className="flex flex-col gap-2.5">
                  {col.links.map((l) => (
                    <li key={l}>
                      <a
                        href="#"
                        className="group relative inline-block text-sm text-white/70 transition-colors duration-500 hover:text-white"
                      >
                        {l}
                        <span className="absolute -bottom-0.5 left-0 h-px w-full origin-left scale-x-0 bg-white transition-transform duration-500 ease-out group-hover:scale-x-100" />
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
        <p className="text-xs text-white/40">© 2026 JobEz. Built for local impact — Gujarat.</p>
      </div>
    </footer>
  )
}

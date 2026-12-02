import { useLayoutEffect, useRef } from "react";
import { ArrowUpRight } from "lucide-react";
import { ensureGsap, smoothScrollTo } from "@/lib/gsap";
import { DUR, EASE, magnetic, pinned, pointerParallax } from "@/lib/motion";
import HeroField from "./HeroField";

type Word = {
  text: string;
  top: string;
  left: string;
  size: string;
  targetTop: string;
};

const STUDENT_WORDS: Word[] = [
  {
    text: "UI/UX",
    top: "20%",
    left: "8%",
    size: "text-2xl md:text-4xl",
    targetTop: "38%",
  },
  {
    text: "VIDEO",
    top: "38%",
    left: "4%",
    size: "text-xl md:text-3xl",
    targetTop: "46%",
  },
  {
    text: "AI",
    top: "58%",
    left: "10%",
    size: "text-3xl md:text-5xl",
    targetTop: "54%",
  },
  {
    text: "BRANDING",
    top: "76%",
    left: "6%",
    size: "text-lg md:text-2xl",
    targetTop: "62%",
  },
  {
    text: "WEB DEV",
    top: "10%",
    left: "22%",
    size: "text-sm md:text-lg",
    targetTop: "30%",
  },
  {
    text: "MOTION",
    top: "86%",
    left: "20%",
    size: "text-sm md:text-lg",
    targetTop: "68%",
  },
];

const BUSINESS_WORDS: Word[] = [
  {
    text: "WEBSITE",
    top: "18%",
    left: "82%",
    size: "text-2xl md:text-4xl",
    targetTop: "38%",
  },
  {
    text: "SOCIAL",
    top: "40%",
    left: "88%",
    size: "text-xl md:text-3xl",
    targetTop: "46%",
  },
  {
    text: "AUTOMATION",
    top: "60%",
    left: "78%",
    size: "text-lg md:text-3xl",
    targetTop: "54%",
  },
  {
    text: "BRANDING",
    top: "78%",
    left: "86%",
    size: "text-lg md:text-2xl",
    targetTop: "62%",
  },
  {
    text: "CAMPAIGNS",
    top: "8%",
    left: "68%",
    size: "text-sm md:text-lg",
    targetTop: "30%",
  },
  {
    text: "LANDING PAGE",
    top: "88%",
    left: "70%",
    size: "text-sm md:text-lg",
    targetTop: "68%",
  },
];

export default function Hero() {
  const sectionRef = useRef<HTMLDivElement>(null);
  const fieldRef = useRef<HTMLDivElement>(null);
  const wordsRef = useRef<HTMLDivElement>(null);
  const headlineRef = useRef<HTMLDivElement>(null);
  const subRef = useRef<HTMLDivElement>(null);
  const previewARef = useRef<HTMLDivElement>(null);
  const previewBRef = useRef<HTMLDivElement>(null);
  const matchRef = useRef<HTMLDivElement>(null);
  const ctaARef = useRef<HTMLAnchorElement>(null);
  const ctaBRef = useRef<HTMLAnchorElement>(null);

  useLayoutEffect(() => {
    const { gsap } = ensureGsap();

    const ctx = gsap.context(() => {
      // ── Page-load sequence. The one legitimate one-shot on the site.
      gsap
        .timeline({ defaults: { ease: EASE.soft } })
        .fromTo(
          "[data-hero-eyebrow]",
          { opacity: 0, x: -14 },
          { opacity: 1, x: 0, duration: DUR.md },
          0.1,
        )
        .fromTo(
          "[data-hero-line]",
          { opacity: 0, yPercent: 108 },
          { opacity: 1, yPercent: 0, duration: DUR.lg, stagger: 0.09 },
          0.15,
        )
        .fromTo(
          subRef.current,
          { opacity: 0, y: 26 },
          { opacity: 1, y: 0, duration: DUR.md },
          0.7,
        )
        .fromTo(
          [previewARef.current, previewBRef.current],
          { opacity: 0, scale: 0.92, y: 18 },
          { opacity: 1, scale: 1, y: 0, duration: DUR.lg, stagger: 0.12 },
          0.85,
        )
        .fromTo(
          "[data-word]",
          { opacity: 0, scale: 0.9, filter: "blur(8px)" },
          {
            opacity: 1,
            scale: 1,
            filter: "blur(0px)",
            duration: DUR.lg,
            stagger: 0.045,
          },
          0.45,
        );

      const mm = gsap.matchMedia();

      mm.add("(min-width: 768px)", () => {
        const studentEls = gsap.utils.toArray<HTMLElement>(
          '[data-word="student"]',
        );
        const businessEls = gsap.utils.toArray<HTMLElement>(
          '[data-word="business"]',
        );
        const allWords = [...studentEls, ...businessEls];

        gsap.set(allWords, {
          yPercent: -50,
          willChange: "transform, opacity, filter",
        });

        const tl = gsap.timeline({
          scrollTrigger: pinned(sectionRef.current, "+=300%"),
        });

        // EVERY tween here is fromTo with immediateRender:false.
        //
        // This is why the portfolio/brief cards were vanishing at random. As a
        // `.to()` at timeline position 0, the exit read its start value the
        // first time it rendered — and if that happened while the load sequence
        // still had them at opacity 0, it recorded 0 as the start and pinned
        // them invisible for the rest of the session. Stating both ends, and
        // refusing to render until the playhead arrives, removes the race.
        tl.fromTo(
          [headlineRef.current, subRef.current],
          { opacity: 1, y: 0, scale: 1 },
          {
            opacity: 0,
            y: -46,
            scale: 0.95,
            ease: EASE.scrub,
            duration: 0.22,
            immediateRender: false,
          },
          0,
        )
          .fromTo(
            [previewARef.current, previewBRef.current],
            { opacity: 1, scale: 1 },
            {
              opacity: 0,
              scale: 0.86,
              ease: EASE.scrub,
              duration: 0.22,
              immediateRender: false,
            },
            0,
          )
          .fromTo(
            fieldRef.current,
            { opacity: 1, scale: 1 },
            {
              opacity: 0.3,
              scale: 1.12,
              ease: EASE.scrub,
              duration: 0.55,
              immediateRender: false,
            },
            0,
          )

          // Skills and needs converge on the centre line. Transform-only, never
          // left/top, so there is no layout work per frame.
          .fromTo(
            studentEls,
            { x: 0, y: 0 },
            {
              x: (_i: number, el: HTMLElement) =>
                window.innerWidth * 0.46 - el.offsetLeft - el.offsetWidth,
              y: (i: number, el: HTMLElement) =>
                (parseFloat(STUDENT_WORDS[i].targetTop) / 100) *
                  window.innerHeight -
                el.offsetTop,
              color: "var(--color-ink)",
              stagger: 0.02,
              ease: EASE.scrub,
              duration: 0.44,
              immediateRender: false,
            },
            0.06,
          )
          .fromTo(
            businessEls,
            { x: 0, y: 0 },
            {
              x: (_i: number, el: HTMLElement) =>
                window.innerWidth * 0.54 - el.offsetLeft,
              y: (i: number, el: HTMLElement) =>
                (parseFloat(BUSINESS_WORDS[i].targetTop) / 100) *
                  window.innerHeight -
                el.offsetTop,
              color: "var(--color-ink)",
              stagger: 0.02,
              ease: EASE.scrub,
              duration: 0.44,
              immediateRender: false,
            },
            0.06,
          )

          // The tags dissolve into the background they came from.
          .fromTo(
            allWords,
            { opacity: 1, filter: "blur(0px)" },
            {
              opacity: 0,
              filter: "blur(14px)",
              ease: EASE.scrub,
              duration: 0.2,
              stagger: 0.012,
              immediateRender: false,
            },
            0.5,
          )

          .fromTo(
            matchRef.current,
            { opacity: 0, scale: 0.62, filter: "blur(10px)" },
            {
              opacity: 1,
              scale: 1,
              filter: "blur(0px)",
              ease: EASE.scrub,
              duration: 0.2,
            },
            0.62,
          )
          .fromTo(
            matchRef.current,
            { scale: 1 },
            {
              scale: 1.16,
              ease: EASE.scrub,
              duration: 0.2,
              immediateRender: false,
            },
            0.82,
          )
          .fromTo(
            matchRef.current,
            { opacity: 1, y: 0 },
            {
              opacity: 0,
              y: -70,
              ease: EASE.scrub,
              duration: 0.14,
              immediateRender: false,
            },
            0.86,
          );
      });

      mm.add("(max-width: 767px)", () => {
        gsap.set(matchRef.current, { display: "none" });
        gsap.fromTo(
          [headlineRef.current, subRef.current],
          { opacity: 1, y: 0 },
          {
            opacity: 0.15,
            y: -40,
            ease: EASE.scrub,
            immediateRender: false,
            scrollTrigger: {
              trigger: sectionRef.current,
              start: "top top",
              end: "bottom top",
              scrub: 0.55,
              invalidateOnRefresh: true,
            },
          },
        );
      });
    }, sectionRef);

    const stops = [
      pointerParallax(fieldRef.current, { strength: 22 }),
      pointerParallax(wordsRef.current, { strength: 10 }),
      pointerParallax(previewARef.current, { strength: 18, rotate: 2 }),
      pointerParallax(previewBRef.current, { strength: 24, rotate: -2 }),
      magnetic(ctaARef.current),
      magnetic(ctaBRef.current),
    ];

    return () => {
      ctx.revert();
      stops.forEach((s) => s());
    };
  }, []);

  return (
    <section ref={sectionRef} id="top" className="relative">
      <div className="relative flex h-screen w-full flex-col justify-center overflow-hidden bg-paper">
        <div ref={fieldRef} className="pointer-events-none absolute inset-0">
          <HeroField />
        </div>

        {/* Keeps the mesh off the type without hiding it. */}
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(58%_46%_at_38%_52%,rgba(245,243,238,0.94)_0%,rgba(245,243,238,0.55)_45%,rgba(245,243,238,0)_78%)]" />

        <div
          ref={wordsRef}
          className="pointer-events-none absolute inset-0 hidden md:block"
        >
          {STUDENT_WORDS.map((w, i) => (
            <div
              key={`s-${w.text}-${i}`}
              data-word="student"
              className={`absolute font-display font-semibold uppercase leading-none tracking-tight text-student/70 ${w.size}`}
              style={{ top: w.top, left: w.left }}
            >
              {w.text}
            </div>
          ))}
          {BUSINESS_WORDS.map((w, i) => (
            <div
              key={`b-${w.text}-${i}`}
              data-word="business"
              className={`absolute font-display font-semibold uppercase leading-none tracking-tight text-business-ink/70 ${w.size}`}
              style={{ top: w.top, left: w.left }}
            >
              {w.text}
            </div>
          ))}
        </div>

        <div
          ref={previewARef}
          data-cursor="view"
          className="absolute left-[14%] top-[68%] hidden w-44 rotate-[-4deg] border border-line bg-white p-3 shadow-sm lg:block"
        >
          <div className="mb-2 h-20 w-full bg-student-dim" />
          <p className="text-[10px] font-medium uppercase tracking-wide text-ink-soft">
            Portfolio preview
          </p>
          <div className="mt-1 h-1 w-1/3 bg-student" />
        </div>
        <div
          ref={previewBRef}
          data-cursor="view"
          className="absolute right-[20%] top-[16%] hidden w-48 rotate-[3deg] border border-line bg-white p-3 shadow-sm lg:block"
        >
          <div className="mb-2 h-20 w-full bg-business-dim" />
          <p className="text-[10px] font-medium uppercase tracking-wide text-ink-soft">
            Business brief
          </p>
          <div className="mt-1 h-1 w-1/3 bg-business" />
        </div>

        <div className="relative z-10 mx-auto w-full max-w-[1440px] px-6 md:px-12">
          <div ref={headlineRef}>
            <div data-hero-eyebrow className="mb-6 flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-ink" />
              <span className="text-xs font-medium uppercase tracking-[0.2em] text-ink-soft">
                A city-wide work network
              </span>
            </div>
            <h1 className="font-display text-[15vw] font-semibold uppercase leading-[0.92] tracking-tight text-ink md:text-[7.4vw] lg:text-[104px]">
              <span className="block overflow-hidden pb-[0.04em]">
                <span data-hero-line className="block">
                  Real work.
                </span>
              </span>
              <span className="block overflow-hidden pb-[0.04em]">
                <span data-hero-line className="block">
                  Right around <span className="text-student">you</span>
                  <span className="text-business-ink">.</span>
                </span>
              </span>
            </h1>
          </div>

          <div
            ref={subRef}
            className="mt-8 flex flex-col gap-8 md:mt-10 md:flex-row md:items-end md:justify-between"
          >
            <p className="max-w-md text-lg leading-relaxed text-ink-soft">
              A local network connecting skilled people with businesses that
              need real digital work.
            </p>
            <div className="flex flex-wrap gap-3">
              <a
                ref={ctaARef}
                href="#business-needs"
                onClick={(e) => {
                  e.preventDefault();
                  smoothScrollTo("#business-needs");
                }}
                className="inline-flex items-center gap-2 rounded-md bg-business px-6 py-3.5 text-sm font-medium text-ink transition-colors hover:bg-business-soft"
              >
                Find Projects <ArrowUpRight size={15} />
              </a>
              <a
                ref={ctaBRef}
                href="#for-students"
                onClick={(e) => {
                  e.preventDefault();
                  smoothScrollTo("#for-students");
                }}
                className="inline-flex items-center gap-2 rounded-md bg-student px-6 py-3.5 text-sm font-medium text-white transition-colors hover:bg-student-soft"
              >
                Find Talent <ArrowUpRight size={15} />
              </a>
            </div>
          </div>
        </div>

        <div
          ref={matchRef}
          className="pointer-events-none absolute inset-0 z-20 hidden items-center justify-center opacity-0 md:flex"
        >
          <span className="font-display text-[16vw] font-semibold uppercase leading-none tracking-tighter text-ink">
            MATCH
          </span>
        </div>
      </div>
    </section>
  );
}

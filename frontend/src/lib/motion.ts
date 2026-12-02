import "gsap/ScrollTrigger";
import { ensureGsap } from "./gsap";

/* ---------------------------------------------------------------------------
   THE RULE
   ---------------------------------------------------------------------------
   Every scroll animation on this site is a pure function of scroll position.

   Nothing is a one-shot toggle. A toggle's result depends on how you arrived —
   which is exactly why the site disagreed with itself on reload, on F12, and
   when scrolling back up: the element's state was a consequence of history
   rather than of position. Scrubbing everything makes the page idempotent. Land
   on any pixel of the document by any route and the frame is identical.

   The only exception is the hero's page-load sequence, which is genuinely a
   one-time event and owns elements the scroll timeline touches only through
   `immediateRender: false` tweens.
--------------------------------------------------------------------------- */

export const DUR = { xs: 0.5, sm: 0.8, md: 1.1, lg: 1.5 } as const;

export const EASE = {
  out: "power3.out",
  inOut: "power2.inOut",
  soft: "expo.out",
  /** Scrubbed timelines are linear; the scroll smoothing provides the easing. */
  scrub: "none",
} as const;

export const TRAVEL = { y: 30, x: 28 } as const;

/**
 * Scrub lag. Low, because `smoothScroll` already makes the scroll position
 * continuous — the smoothing happens upstream now, so the scrub only needs to
 * take the edge off rather than paper over stepped wheel input.
 */
export const SCRUB = 0.55;

export const STEP = 0.08;

export function docPriority(el: Element | string | null | undefined) {
  const node = typeof el === "string" ? document.querySelector(el) : el;
  if (!node) return 0;
  return -Math.round((node.getBoundingClientRect().top + window.scrollY) / 100);
}

export function pinned(
  trigger: Element | null,
  end: string | (() => string),
  extra: Partial<ScrollTrigger.Vars> = {},
): ScrollTrigger.Vars {
  return {
    trigger,
    start: "top top",
    end,
    scrub: SCRUB,
    pin: true,
    pinSpacing: true,
    refreshPriority: docPriority(trigger),
    ...extra,
  };
}

/**
 * A reveal driven entirely by scroll position.
 *
 * The element is at 0% when the trigger reaches `start` and 100% by `end`,
 * every time, in both directions, with no memory of how it got there. This one
 * change is what makes reverse scrolling and reloads behave.
 */
export function reveal(
  targets: gsap.TweenTarget,
  opts: {
    trigger?: Element | string | null;
    start?: string;
    end?: string;
    y?: number;
    x?: number;
    scale?: number;
    stagger?: number;
  } = {},
) {
  const { gsap } = ensureGsap();
  const {
    trigger,
    start = "top 88%",
    end = "top 52%",
    y = TRAVEL.y,
    x = 0,
    scale = 1,
    stagger = STEP,
  } = opts;

  return gsap.fromTo(
    targets,
    { opacity: 0, y, x, scale },
    {
      opacity: 1,
      y: 0,
      x: 0,
      scale: 1,
      stagger,
      ease: EASE.scrub,
      scrollTrigger: {
        trigger: trigger ?? (targets as Element),
        start,
        end,
        scrub: SCRUB,
        invalidateOnRefresh: true,
        refreshPriority: docPriority(trigger ?? (targets as Element)),
      },
    },
  );
}

/**
 * Stacked panels as one sequence on a scrubbed timeline.
 *
 * Both halves are `fromTo`. An exit written as `to()` reads its start value the
 * first time it renders — which in a scrubbed timeline is while the panel is
 * still at `opacity: 0` from its own entrance, making the exit "animate 0 to 0"
 * and leaving panels stacked on top of each other.
 */
export function sequencePanels(
  tl: gsap.core.Timeline,
  panels: Element[],
  { y = 26, blur = 6 }: { y?: number; blur?: number } = {},
) {
  const { gsap } = ensureGsap();
  const n = panels.length;
  const IN = 0.085;
  const OUT = 0.085;

  // Force total length to exactly 1 so ScrollTrigger progress maps to the slots.
  tl.to({}, { duration: 1 }, 0);

  panels.forEach((panel, i) => {
    const slotStart = i / n;
    const slotEnd = (i + 1) / n;
    const inAt = Math.max(0, slotStart - 0.02);
    const outAt = slotEnd - 0.1;

    if (i === 0) {
      gsap.set(panel, { opacity: 1, y: 0, filter: "blur(0px)" });
    } else {
      tl.fromTo(
        panel,
        { opacity: 0, y, filter: `blur(${blur}px)` },
        {
          opacity: 1,
          y: 0,
          filter: "blur(0px)",
          ease: EASE.scrub,
          duration: IN,
          immediateRender: true,
        },
        inAt,
      );
    }

    if (i < n - 1) {
      tl.fromTo(
        panel,
        { opacity: 1, y: 0, filter: "blur(0px)" },
        {
          opacity: 0,
          y: -y,
          filter: `blur(${blur}px)`,
          ease: EASE.scrub,
          duration: OUT,
          immediateRender: false,
        },
        outAt,
      );
    }
  });
}

/** Which panel a progress value belongs to. */
export function activeIndex(progress: number, n: number) {
  return Math.min(n - 1, Math.max(0, Math.floor(progress * n * 0.999)));
}

/** Elements lean toward the cursor and settle back. Returns a cleanup fn. */
export function pointerParallax(
  el: Element | null,
  { strength = 14, rotate = 0 }: { strength?: number; rotate?: number } = {},
) {
  if (!el || typeof window === "undefined") return () => {};
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    return () => {};
  if (!window.matchMedia("(pointer: fine)").matches) return () => {};

  const { gsap } = ensureGsap();
  const xTo = gsap.quickTo(el, "x", { duration: 1.1, ease: EASE.out });
  const yTo = gsap.quickTo(el, "y", { duration: 1.1, ease: EASE.out });
  const rTo = gsap.quickTo(el, "rotate", { duration: 1.3, ease: EASE.out });

  const onMove = (e: PointerEvent) => {
    const nx = e.clientX / window.innerWidth - 0.5;
    const ny = e.clientY / window.innerHeight - 0.5;
    xTo(nx * strength);
    yTo(ny * strength);
    if (rotate) rTo(nx * rotate);
  };
  const onLeave = () => {
    xTo(0);
    yTo(0);
    if (rotate) rTo(0);
  };

  window.addEventListener("pointermove", onMove, { passive: true });
  window.addEventListener("pointerleave", onLeave);
  return () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerleave", onLeave);
  };
}

/** Magnetic hover for buttons. */
export function magnetic(el: Element | null, strength = 0.3) {
  if (!(el instanceof HTMLElement) || typeof window === "undefined")
    return () => {};
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    return () => {};
  if (!window.matchMedia("(pointer: fine)").matches) return () => {};

  const { gsap } = ensureGsap();
  const xTo = gsap.quickTo(el, "x", { duration: 0.6, ease: EASE.out });
  const yTo = gsap.quickTo(el, "y", { duration: 0.6, ease: EASE.out });

  const onMove = (e: PointerEvent) => {
    const r = el.getBoundingClientRect();
    xTo((e.clientX - (r.left + r.width / 2)) * strength);
    yTo((e.clientY - (r.top + r.height / 2)) * strength);
  };
  const onLeave = () => {
    gsap.to(el, { x: 0, y: 0, duration: 0.9, ease: "elastic.out(1, 0.5)" });
  };

  el.addEventListener("pointermove", onMove);
  el.addEventListener("pointerleave", onLeave);
  return () => {
    el.removeEventListener("pointermove", onMove);
    el.removeEventListener("pointerleave", onLeave);
  };
}

export function prefersReducedMotion() {
  if (typeof window === "undefined") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

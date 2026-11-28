// DESIGN §7.1: the only place where a duration or an easing is written.
import type { Transition, Variants } from "motion/react";

export const EASE_OUT = [0.22, 1, 0.36, 1] as const;
export const EASE_IN = [0.4, 0, 1, 1] as const;
export const T = { fast: 0.15, base: 0.25, slow: 0.4, story: 0.7 } as const;
export const SPRING_POP: Transition = { type: "spring", stiffness: 400, damping: 28 };
export const STAGGER = 0.04;

/** Sidebar page change (DESIGN §7.2): out 200 ms ease-in, in 300 ms ease-out. */
export const page: Variants = {
  initial: { opacity: 0, y: 12 },
  enter: { opacity: 1, y: 0, transition: { duration: 0.3, ease: EASE_OUT } },
  exit: { opacity: 0, y: -8, transition: { duration: 0.2, ease: EASE_IN } },
};

/** transitions.dev « Page side-by-side »: list -> commune profile. `custom` = direction (1 forward, -1 back). */
export const pageSlide: Variants = {
  initial: (dir: number) => ({ opacity: 0, x: dir > 0 ? "40%" : "-30%" }),
  enter: { opacity: 1, x: 0, transition: { duration: T.slow, ease: EASE_OUT } },
  exit: (dir: number) => ({
    opacity: 0, x: dir > 0 ? "-30%" : "40%", transition: { duration: 0.28, ease: EASE_IN },
  }),
};

/** « Panel reveal »: floating cards and the CommuneCard. */
export const panel: Variants = {
  hidden: { opacity: 0, scale: 0.96, y: 8 },
  shown: { opacity: 1, scale: 1, y: 0, transition: { duration: T.slow, ease: EASE_OUT } },
  gone: { opacity: 0, scale: 0.98, transition: { duration: 0.2, ease: EASE_IN } },
};

/** Lists and KPI grids: children rise one after the other (max 10 staggered). */
export const list: Variants = {
  hidden: {},
  shown: { transition: { staggerChildren: STAGGER } },
};
export const item: Variants = {
  hidden: { opacity: 0, y: 10 },
  shown: { opacity: 1, y: 0, transition: { duration: T.slow, ease: EASE_OUT } },
};

/** Reduced motion: everything becomes an instant cross-fade. */
export const reduced: Variants = {
  initial: { opacity: 0 },
  enter: { opacity: 1, transition: { duration: 0.12 } },
  exit: { opacity: 0, transition: { duration: 0.08 } },
};

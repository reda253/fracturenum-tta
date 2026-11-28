// The Tizi mark: a low, connected coast (with a signal) and the high Rif, with
// the pass (tizi) between them. Same drawing as public/favicon.svg.
// `animated` builds it piece by piece for the splash screen.
import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { EASE_OUT } from "../motion/variants";

const TEAL = "#0E6E64";

export function TiziMark({ size = 40, animated = false, delay = 0 }: {
  size?: number; animated?: boolean; delay?: number;
}) {
  const reduce = useReducedMotion();
  const clip = useId();
  const on = animated && !reduce;
  const t = (s: number) => delay + s;
  const rise = (at: number) => on
    ? { initial: { y: 30 }, animate: { y: 0 }, transition: { type: "spring" as const, stiffness: 220, damping: 22, delay: t(at) } }
    : {};
  const draw = (at: number, d = 0.3) => on
    ? { initial: { pathLength: 0, opacity: 0 }, animate: { pathLength: 1, opacity: 1 },
        transition: { duration: d, ease: EASE_OUT, delay: t(at), opacity: { duration: 0.05, delay: t(at) } } }
    : {};

  return (
    <svg width={size} height={size} viewBox="0 0 48 48" role="img" aria-label="Tizi" style={{ overflow: "visible" }}>
      <defs>
        <clipPath id={clip}><rect width="48" height="48" rx="12" /></clipPath>
      </defs>
      <motion.rect
        width="48" height="48" rx="12" fill={TEAL}
        style={{ transformOrigin: "24px 24px", transformBox: "view-box" }}
        {...(on ? { initial: { scale: 0.4, opacity: 0 }, animate: { scale: 1, opacity: 1 },
                    transition: { type: "spring", stiffness: 300, damping: 20, delay: t(0) } } : {})}
      />
      <g clipPath={`url(#${clip})`}>
        <motion.g {...rise(0.45)}>
          <path d="M18 37 31 10 44 37Z" fill="#C25A2C" />
          <path d="M31 10 35.2 18.7 32.8 17.4 31 19.6 29.2 17.4 26.8 18.7Z" fill="#7E2A10" />
        </motion.g>
        <motion.path d="M4 37 15 19 26 37Z" fill="#F6C89A" {...rise(0.3)} />
        <motion.path d="M15 19 27.4 39.3" stroke={TEAL} strokeWidth="3.2" strokeLinecap="round" fill="none" {...draw(0.75)} />
      </g>
      <motion.circle cx="15" cy="12.6" r="2" fill="#FFFFFF"
        style={{ transformOrigin: "15px 12.6px", transformBox: "view-box" }}
        {...(on ? { initial: { scale: 0 }, animate: { scale: 1 },
                    transition: { type: "spring", stiffness: 500, damping: 18, delay: t(0.95) } } : {})} />
      <motion.path d="M10.6 9a6.3 6.3 0 0 1 8.8 0" fill="none" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round"
        {...draw(1.05, 0.2)} />
      <motion.path d="M7.7 6a10.4 10.4 0 0 1 14.6 0" fill="none" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round"
        strokeOpacity={0.55} {...draw(1.2, 0.22)} />
    </svg>
  );
}

/** Logo + name, used in the splash screen (large) and the sidebar (small).
 *  Animated: the name's box grows from width 0, so the centred row pushes the
 *  tile to the left while the name slides out from behind it. */
export function TiziLockup({ size = 96, animated = false, tagline }: {
  size?: number; animated?: boolean; tagline?: string;
}) {
  const reduce = useReducedMotion();
  const on = animated && !reduce;
  const word = size * 0.78;
  return (
    <div className="flex flex-col items-center">
      <div className="flex items-center">
        <TiziMark size={size} animated={animated} />
        <motion.div
          className="overflow-hidden"
          initial={on ? { width: 0 } : false}
          animate={{ width: "auto" }}
          transition={{ duration: 0.6, ease: EASE_OUT, delay: 1.45 }}
        >
          <motion.div
            initial={on ? { x: "-60%", opacity: 0 } : false}
            animate={{ x: 0, opacity: 1 }}
            transition={{ duration: 0.6, ease: EASE_OUT, delay: 1.5 }}
            className="whitespace-nowrap font-medium tracking-tight text-ink"
            style={{ fontSize: word, lineHeight: 1.1, paddingLeft: size * 0.24, paddingRight: 4 }}
          >
            Tizi
          </motion.div>
        </motion.div>
      </div>
      {tagline && (
        <motion.p
          initial={on ? { y: 8, opacity: 0 } : false}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.45, ease: EASE_OUT, delay: 2.0 }}
          className="mt-5 text-center text-muted"
          style={{ fontSize: Math.max(14, size * 0.2) }}
        >
          {tagline}
        </motion.p>
      )}
    </div>
  );
}

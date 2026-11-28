// transitions.dev « Number pop-in », « Spinning counter » and « Number subtle change »,
// re-implemented with Motion (motion/README.md).
//   pop:    first mount only, digits rise with a spring and count up from 0
//   spin:   first mount only, longer count-up (intro counters), 900 ms ease-out
//   subtle: every change animates from the PREVIOUS value, never from 0 (250 ms)
import { animate, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef } from "react";
import { fmtInt } from "../data/format";
import { EASE_OUT, SPRING_POP } from "../motion/variants";

interface Props {
  value: number;
  mode?: "pop" | "spin" | "subtle";
  format?: (n: number) => string;
  className?: string;
  delay?: number;
}

export function AnimatedNumber({ value, mode = "subtle", format = fmtInt, className = "", delay = 0 }: Props) {
  const ref = useRef<HTMLSpanElement>(null);
  const shown = useRef<number | null>(null);
  const reduce = useReducedMotion();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const from = shown.current;
    const firstMount = from === null;
    if (reduce || (!firstMount && mode !== "subtle") || from === value) {
      el.textContent = format(value);
      shown.current = value;
      return;
    }
    const start = firstMount ? 0 : from;
    const duration = mode === "spin" ? 0.9 : mode === "pop" ? 0.7 : 0.25;
    const controls = animate(start, value, {
      duration, delay: firstMount ? delay : 0, ease: EASE_OUT,
      onUpdate: (v) => { el.textContent = format(v); shown.current = v; },
      onComplete: () => { shown.current = value; },
    });
    return () => controls.stop();
  }, [value, mode, format, reduce, delay]);

  const initial = reduce ? false : mode === "pop" ? { y: "40%", opacity: 0, rotateX: 50 }
    : mode === "spin" ? { opacity: 0 } : false;
  return (
    <motion.span
      ref={ref}
      className={`num inline-block ${className}`}
      initial={initial}
      animate={{ y: 0, opacity: 1, rotateX: 0 }}
      transition={mode === "pop" ? { ...SPRING_POP, delay } : { duration: 0.3, delay }}
      style={{ transformPerspective: 400 }}
      aria-live={mode === "subtle" ? "polite" : undefined}
    >
      {format(reduce ? value : mode === "subtle" ? value : 0)}
    </motion.span>
  );
}

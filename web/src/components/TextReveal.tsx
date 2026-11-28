// transitions.dev « Texts reveal »: each line rises from behind a mask, 80-ms stagger.
import { motion, useReducedMotion } from "motion/react";
import { EASE_OUT, T } from "../motion/variants";

export function TextReveal({ lines, className = "", delay = 0, as = "h1" }: {
  lines: string[]; className?: string; delay?: number; as?: "h1" | "h2" | "p";
}) {
  const reduce = useReducedMotion();
  const Tag = motion[as];
  return (
    <Tag className={className}>
      {lines.map((line, i) => (
        <span key={line} className="block overflow-hidden pb-[0.08em]">
          <motion.span
            className="block"
            initial={reduce ? false : { y: "105%" }}
            animate={{ y: 0 }}
            transition={{ duration: T.slow, ease: EASE_OUT, delay: delay + i * 0.08 }}
          >
            {line}
          </motion.span>
        </span>
      ))}
    </Tag>
  );
}

// CoverageBars (DESIGN §4): « Notre choix » vs the naive rules, in people.
// Bars move with a spring when N, T or the priority changes (no replay from 0).
import { motion, useReducedMotion } from "motion/react";
import { fmtInt } from "../data/format";

export function CoverageBars({ rows }: { rows: { label: string; value: number; ours?: boolean }[] }) {
  const reduce = useReducedMotion();
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="flex flex-col gap-2.5">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="mb-1 flex justify-between text-caption">
            <span className={r.ours ? "font-medium text-ink" : "text-muted"}>{r.label}</span>
            <span className="num text-muted">{fmtInt(r.value)}</span>
          </div>
          <div className="h-2.5 overflow-hidden rounded-full bg-bg">
            <motion.div
              className="h-full origin-left rounded-full"
              style={{ background: r.ours ? "var(--accent)" : "#B9BEBC" }}
              initial={reduce ? false : { scaleX: 0 }}
              animate={{ scaleX: r.value / max }}
              transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 260, damping: 32 }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

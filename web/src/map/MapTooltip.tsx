// transitions.dev « Tooltip open/close »: 80-ms delay, 120-ms rise in, instant out.
import { AnimatePresence, motion } from "motion/react";

export interface TooltipState { x: number; y: number; key: string; title: string; lines: string[] }

export function MapTooltip({ state }: { state: TooltipState | null }) {
  return (
    <AnimatePresence>
      {state && (
        <motion.div
          key="tip"
          role="tooltip"
          className="pointer-events-none absolute z-30 min-w-40 rounded-xl bg-surface px-3 py-2 shadow-card"
          initial={{ opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0, x: state.x + 14, top: state.y + 14,
                     transition: { opacity: { delay: 0.08, duration: 0.12 }, y: { delay: 0.08, duration: 0.12 },
                                   x: { duration: 0.08 }, top: { duration: 0.08 } } }}
          exit={{ opacity: 0, transition: { duration: 0 } }}
          style={{ left: 0, top: state.y + 14 }}
        >
          <div className="text-label font-medium">{state.title}</div>
          {state.lines.map((l) => (
            <div key={l} className="text-caption text-muted">{l}</div>
          ))}
        </motion.div>
      )}
    </AnimatePresence>
  );
}

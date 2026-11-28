// transitions.dev « Tabs sliding »: the pill indicator follows the active option.
import { motion, useReducedMotion } from "motion/react";
import { useId, type KeyboardEvent } from "react";

export function PillTabs<T extends string | number>({ options, value, onChange, label }: {
  options: { value: T; label: string }[]; value: T; onChange: (v: T) => void; label: string;
}) {
  const id = useId();
  const reduce = useReducedMotion();
  const idx = options.findIndex((o) => o.value === value);
  const onKey = (e: KeyboardEvent) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const next = (idx + (e.key === "ArrowRight" ? 1 : -1) + options.length) % options.length;
    onChange(options[next].value);
  };
  return (
    <div role="radiogroup" aria-label={label} onKeyDown={onKey}
         className="inline-flex w-full rounded-full bg-bg p-1">
      {options.map((o) => {
        const active = o.value === value;
        return (
          <button
            key={String(o.value)}
            type="button"
            role="radio"
            aria-checked={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(o.value)}
            className={`relative flex-1 rounded-full px-3 py-1.5 text-label font-medium transition-colors ${active ? "text-accent" : "text-muted hover:text-ink"}`}
          >
            {active && (
              <motion.span
                layoutId={`pill-${id}`}
                className="absolute inset-0 rounded-full bg-surface shadow-[0_2px_8px_rgba(16,35,31,.1)]"
                transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 500, damping: 38 }}
              />
            )}
            <span className="relative">{o.label}</span>
          </button>
        );
      })}
    </div>
  );
}

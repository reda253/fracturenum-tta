// transitions.dev « Magnetic slider »: while dragging, the thumb snaps to the
// ticks 5/10/20/30 when it comes within one step. Keyboard keeps exact values:
// arrows ±1, PageUp/PageDown ±5, Home/End.
import { motion, useReducedMotion } from "motion/react";
import { useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

const TICKS = [1, 5, 10, 20, 30];

export function Slider({ value, onChange, min = 1, max = 30, label }: {
  value: number; onChange: (v: number) => void; min?: number; max?: number; label: string;
}) {
  const track = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState(false);
  const reduce = useReducedMotion();
  const pct = (v: number) => ((v - min) / (max - min)) * 100;

  const fromPointer = (clientX: number) => {
    const r = track.current!.getBoundingClientRect();
    const raw = min + ((clientX - r.left) / r.width) * (max - min);
    let v = Math.round(Math.min(max, Math.max(min, raw)));
    const near = TICKS.find((t) => Math.abs(t - raw) <= 0.9);
    if (near !== undefined) v = near;
    if (v !== value) onChange(v);
  };
  const down = (e: PointerEvent) => {
    (e.target as Element).setPointerCapture?.(e.pointerId);
    setDrag(true);
    fromPointer(e.clientX);
  };
  const key = (e: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5 }[e.key];
    let v: number | undefined;
    if (step) v = value + step;
    if (e.key === "Home") v = min;
    if (e.key === "End") v = max;
    if (v === undefined) return;
    e.preventDefault();
    onChange(Math.min(max, Math.max(min, v)));
  };
  const spring = reduce ? { duration: 0 } : { type: "spring" as const, stiffness: 700, damping: 40 };

  return (
    <div className="select-none pt-9 pb-6">
      <div
        ref={track}
        className="relative h-1.5 cursor-pointer rounded-full bg-line touch-none"
        onPointerDown={down}
        onPointerMove={(e) => drag && fromPointer(e.clientX)}
        onPointerUp={() => setDrag(false)}
        onPointerCancel={() => setDrag(false)}
      >
        <motion.div className="absolute inset-y-0 left-0 rounded-full bg-accent"
                    animate={{ width: `${pct(value)}%` }} transition={spring} />
        {TICKS.map((t) => (
          <span key={t} className="absolute top-4 -translate-x-1/2 text-caption text-muted num"
                style={{ left: `${pct(t)}%` }}>{t}</span>
        ))}
        <motion.div
          role="slider"
          tabIndex={0}
          aria-label={label}
          aria-valuemin={min}
          aria-valuemax={max}
          aria-valuenow={value}
          onKeyDown={key}
          className="absolute top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-accent bg-surface shadow-card"
          animate={{ left: `${pct(value)}%`, scale: drag ? 1.15 : 1 }}
          transition={spring}
        >
          <span className="num absolute -top-8 left-1/2 -translate-x-1/2 rounded-full bg-accent px-2 py-0.5 text-caption font-medium text-white">
            {value}
          </span>
        </motion.div>
      </div>
    </div>
  );
}

// TypeCard (DESIGN §4): persona-style profile card. « Card resize » on click
// (Motion layout animation) and a subtle « 3D tilt » (max 4°, no glare).
import { motion, useMotionValue, useReducedMotion, useSpring } from "motion/react";
import type { PointerEvent } from "react";
import { copy } from "../copy.fr";
import { fmtInt } from "../data/format";
import type { Axis, Commune, TypeProfile } from "../data/types";
import { TYPE_COLORS } from "../map/style";
import { EASE_OUT, T } from "../motion/variants";

const AXES: Axis[] = ["A", "B", "C", "D"];

export function TypeCard({ type, examples, open, onToggle, onHover }: {
  type: TypeProfile; examples: Commune[]; open: boolean;
  onToggle: () => void; onHover: (t: number | null) => void;
}) {
  const reduce = useReducedMotion();
  const rx = useSpring(useMotionValue(0), { stiffness: 300, damping: 30 });
  const ry = useSpring(useMotionValue(0), { stiffness: 300, damping: 30 });
  const move = (e: PointerEvent<HTMLElement>) => {
    if (reduce || open) return;
    const r = e.currentTarget.getBoundingClientRect();
    ry.set(((e.clientX - r.left) / r.width - 0.5) * 8);
    rx.set(-((e.clientY - r.top) / r.height - 0.5) * 8);
  };
  const reset = () => { rx.set(0); ry.set(0); onHover(null); };
  const color = TYPE_COLORS[type.type - 1];
  return (
    <motion.article
      layout={!reduce}
      transition={{ layout: { duration: T.slow, ease: EASE_OUT } }}
      onPointerMove={move}
      onPointerEnter={() => onHover(type.type)}
      onPointerLeave={reset}
      style={{ rotateX: rx, rotateY: ry, transformPerspective: 900 }}
      className="card pointer-events-auto flex min-w-0 flex-col gap-3"
    >
      <button type="button" onClick={onToggle} aria-expanded={open} className="flex flex-col gap-3 text-left">
        <div className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full border border-black/10" style={{ background: color }} />
          <span className="text-caption text-muted">{copy.card.typeN(type.type)}</span>
        </div>
        <h2 className="text-h2 font-medium">{type.label}</h2>
        <p className="text-label text-muted">
          <span className="num text-ink">{type.n_communes}</span> {copy.accueil.communes} ·{" "}
          <span className="num text-ink">{fmtInt(type.population)}</span> {copy.accueil.inhabitants}
        </p>
        <ul className="flex flex-col gap-1.5">
          {AXES.map((a) => (
            <li key={a} className="grid grid-cols-[110px_1fr_28px] items-center gap-2 text-caption">
              <span className="text-muted">{copy.axes[a]}</span>
              <span className="h-1.5 overflow-hidden rounded-full bg-bg">
                <span className="block h-full rounded-full" style={{ width: `${type.axes[a] * 100}%`, background: "var(--vuln-4)" }} />
              </span>
              <span className="num text-right">{Math.round(type.axes[a] * 100)}</span>
            </li>
          ))}
        </ul>
        <p className="text-label">→ {type.policy}</p>
      </button>
      {open && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.15 } }}
                    className="flex flex-col gap-2 border-t border-line pt-3 text-label">
          <p><span className="font-medium">{copy.profils.provinces} : </span>{type.provinces}</p>
          <p><span className="font-medium">{copy.profils.examples} : </span>{examples.map((c) => c.name).join(", ")}</p>
        </motion.div>
      )}
    </motion.article>
  );
}

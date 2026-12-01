// « Pourquoi ce score ? »: the 4 sector scores behind the global score, with
// their rank, and the comparison that explains the gap between two communes.
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { copy } from "../copy.fr";
import { fmtDec } from "../data/format";
import { AXES, contributions, explainGap } from "../data/scores";
import type { Axis, BreakdownItem, Commune } from "../data/types";
import { EASE_OUT } from "../motion/variants";

/** The indicators behind one sector score. */
function AxisDetail({ items, isRural }: { items: BreakdownItem[]; isRural: boolean }) {
  return (
    <motion.ul initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
               transition={{ duration: 0.25, ease: EASE_OUT }}
               className="mb-1 ml-3 flex flex-col gap-2 overflow-hidden border-l-2 border-line pl-3">
      <li className="text-caption text-muted">{copy.commune.whyDetail(items.filter((i) => i.weight > 0).length)}</li>
      {items.map((i) => {
        const missing = i.score == null || i.weight === 0;
        return (
          <li key={i.key} className="grid grid-cols-[1fr_auto] gap-x-3 text-caption">
            <span className="min-w-0">
              <span className="text-ink">{i.label_fr}</span>
              {i.value != null && (
                <span className="num text-muted"> · {fmtDec(i.value, Number.isInteger(i.value) ? 0 : 1)}{i.unit ? ` ${i.unit}` : ""}</span>
              )}
              {i.weight === 0.5 && <span className="block text-muted">{copy.commune.halfWeight}</span>}
            </span>
            <span className="num whitespace-nowrap text-right">
              {missing
                ? <span className="text-muted">{isRural ? copy.commune.noValue : copy.commune.notUrban}</span>
                : <><span className="font-medium">{fmtDec(i.score!, 0)}</span><span className="text-muted"> · {copy.commune.rank146(i.rank!)}</span></>}
            </span>
          </li>
        );
      })}
    </motion.ul>
  );
}

export function ScoreBreakdown({ commune, ranks }: { commune: Commune; ranks: Record<Axis, number> }) {
  const reduce = useReducedMotion();
  const [open, setOpen] = useState<Axis | null>(null);
  const parts = AXES.map((a) => fmtDec(commune.axes[a] * 100, 0)).join(" + ");
  const detail = commune.breakdown;
  return (
    <div className="flex flex-col gap-1.5" data-testid="score-breakdown">
      <p className="mb-1 text-caption text-muted">{copy.commune.whyLead}</p>
      {AXES.map((a, i) => {
        const v = commune.axes[a] * 100;
        const row = (
          <>
            <span className="flex items-center gap-1 truncate text-left">
              {detail && <span aria-hidden className={`text-caption text-muted transition-transform ${open === a ? "rotate-90" : ""}`}>▸</span>}
              {copy.axes[a]}
            </span>
            <span className="h-2.5 overflow-hidden rounded-full bg-bg">
              <motion.span className="block h-full origin-left rounded-full" style={{ background: "var(--vuln-4)" }}
                           initial={reduce ? false : { scaleX: 0 }} animate={{ scaleX: v / 100 }}
                           transition={{ duration: 0.6, ease: EASE_OUT, delay: i * 0.05 }} />
            </span>
            <span className="num text-right font-medium">{fmtDec(v, 0)}</span>
            <span className="num text-right text-caption text-muted">{copy.commune.rank146(ranks[a])}</span>
          </>
        );
        const grid = "grid w-full grid-cols-[140px_1fr_34px_56px] items-center gap-2 rounded-lg px-1 py-1 text-label";
        return (
          <div key={a}>
            {detail
              ? <button type="button" className={`${grid} hover:bg-bg`} aria-expanded={open === a}
                        aria-label={copy.commune.whyOpen(copy.axes[a])} onClick={() => setOpen(open === a ? null : a)}>{row}</button>
              : <div className={grid}>{row}</div>}
            <AnimatePresence initial={false}>
              {detail && open === a && <AxisDetail key={a} items={detail[a]} isRural={commune.is_rural} />}
            </AnimatePresence>
          </div>
        );
      })}
      <div className="mt-1 grid grid-cols-[140px_1fr_34px_56px] items-center gap-2 border-t border-line px-1 pt-2 text-label">
        <span className="font-medium">{copy.commune.globalRow}</span>
        <span className="num text-caption text-muted">{copy.commune.whyFormula(parts, fmtDec(commune.ivnc, 1))}</span>
        <span className="num text-right font-medium">{fmtDec(commune.ivnc, 0)}</span>
        <span className="num text-right text-caption text-muted">{copy.commune.rank146(commune.rank)}</span>
      </div>
    </div>
  );
}

/** Diverging bars: left = the axis makes `a` less fragile than `b`, right = more fragile. */
export function CompareGap({ a, b }: { a: Commune; b: Commune }) {
  const reduce = useReducedMotion();
  const contrib = contributions(a, b);
  const max = Math.max(1, ...AXES.map((x) => Math.abs(contrib[x])));
  return (
    <div className="flex flex-col gap-3" data-testid="compare-gap">
      <p className="text-body font-medium">{explainGap(a, b, copy.axes)}</p>
      <p className="text-caption text-muted">{copy.commune.compareLead(a.name, b.name)}</p>
      <div className="flex justify-between text-caption text-muted">
        <span>{copy.commune.compareBetter(a.name)}</span>
        <span>{copy.commune.compareWorse(b.name)}</span>
      </div>
      {AXES.map((x) => {
        const v = contrib[x];
        const w = (Math.abs(v) / max) * 50;
        return (
          <div key={x} className="grid grid-cols-[130px_1fr_48px] items-center gap-2 text-label">
            <span className="truncate">{copy.axes[x]}</span>
            <span className="relative h-3 rounded-full bg-bg">
              <span className="absolute inset-y-0 left-1/2 w-px bg-line" />
              <motion.span
                className="absolute inset-y-0 rounded-full"
                style={{ background: v < 0 ? "var(--accent)" : "var(--vuln-4)", ...(v < 0 ? { right: "50%" } : { left: "50%" }) }}
                initial={reduce ? false : { width: 0 }} animate={{ width: `${w}%` }}
                transition={{ duration: 0.6, ease: EASE_OUT }}
              />
            </span>
            <span className="num text-right">{v >= 0 ? "+" : "−"}{fmtDec(Math.abs(v), 1)}</span>
          </div>
        );
      })}
      <div className="grid grid-cols-[130px_1fr_48px] items-center gap-2 border-t border-line pt-2 text-label font-medium">
        <span>{copy.commune.globalRow}</span>
        <span className="num text-caption font-normal text-muted">{fmtDec(a.ivnc, 1)} − {fmtDec(b.ivnc, 1)}</span>
        <span className="num text-right">{a.ivnc - b.ivnc >= 0 ? "+" : "−"}{fmtDec(Math.abs(a.ivnc - b.ivnc), 1)}</span>
      </div>
    </div>
  );
}

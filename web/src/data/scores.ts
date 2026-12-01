// Sector scores: the 4 axes behind the global score, their ranks, colour
// classes, and the breakdown of the gap between two communes.
// The global score is the mean of the 4 axes x 100 (src/index.py aggregate),
// so each axis contributes a quarter of its gap to the global gap.
import type { Axis, Commune } from "./types";

export const AXES: Axis[] = ["A", "B", "C", "D"];
export type ScoreKey = "ivnc" | Axis;

/** Score on 0-100 for the global score or one axis. */
export const scoreOf = (c: Commune, key: ScoreKey): number =>
  key === "ivnc" ? c.ivnc : c.axes[key] * 100;

/** Rank of every commune on every axis: 1 = most fragile. Ties keep the global order. */
export function axisRanks(communes: Commune[]): Map<string, Record<Axis, number>> {
  const out = new Map<string, Record<Axis, number>>(
    communes.map((c) => [c.code, { A: 0, B: 0, C: 0, D: 0 }]),
  );
  for (const a of AXES) {
    [...communes]
      .sort((x, y) => y.axes[a] - x.axes[a] || x.rank - y.rank)
      .forEach((c, i) => { out.get(c.code)![a] = i + 1; });
  }
  return out;
}

/** Rank on a score key (the global rank comes from the index itself). */
export const rankOf = (c: Commune, key: ScoreKey, ranks: Map<string, Record<Axis, number>>): number =>
  key === "ivnc" ? c.rank : ranks.get(c.code)![key];

/** Linear-interpolated quantile, as pandas does. */
function quantile(sorted: number[], q: number): number {
  const pos = (sorted.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}

export interface ScoreClasses {
  classOf: Map<string, number>;                 // code -> 1..5
  bounds: { min: number; max: number }[];       // observed range of each class
}

/** Five classes of equal size (quintiles), like the global score's classes. */
export function quintileClasses(communes: Commune[], key: ScoreKey): ScoreClasses {
  const values = communes.map((c) => scoreOf(c, key));
  const sorted = [...values].sort((a, b) => a - b);
  const cuts = [0.2, 0.4, 0.6, 0.8].map((q) => quantile(sorted, q));
  const classOf = new Map<string, number>();
  const bounds = Array.from({ length: 5 }, () => ({ min: Infinity, max: -Infinity }));
  communes.forEach((c, i) => {
    const v = values[i];
    const k = 1 + cuts.filter((cut) => v > cut).length;
    classOf.set(c.code, k);
    bounds[k - 1].min = Math.min(bounds[k - 1].min, v);
    bounds[k - 1].max = Math.max(bounds[k - 1].max, v);
  });
  return { classOf, bounds };
}

/** Points of global score each axis adds to the gap a - b (sums to the global gap). */
export function contributions(a: Commune, b: Commune): Record<Axis, number> {
  return Object.fromEntries(AXES.map((x) => [x, ((a.axes[x] - b.axes[x]) * 100) / 4])) as Record<Axis, number>;
}

const fmt1 = (n: number) =>
  new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(n);

/** Axes listed in French: « le réseau, l'isolement et les compétences ». */
function listAxes(axes: Axis[], labels: Record<string, string>): string {
  const names = axes.map((x) => labels[x].toLowerCase());
  return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} et ${names[names.length - 1]}`;
}

/**
 * A plain sentence that explains why commune a is above or below commune b.
 * Axes that move the global score by less than `minor` points are not named.
 */
export function explainGap(a: Commune, b: Commune, labels: Record<string, string>, minor = 0.5): string {
  const contrib = contributions(a, b);
  const gap = a.ivnc - b.ivnc;
  const byWeight = [...AXES].sort((x, y) => Math.abs(contrib[y]) - Math.abs(contrib[x]));
  if (Math.abs(gap) < 0.05) return `${a.name} et ${b.name} ont le même score (${fmt1(a.ivnc)}).`;
  const aLess = gap < 0;
  // axes that push in the direction of the gap, and those that push against it
  const forGap = byWeight.filter((x) => Math.sign(contrib[x]) === Math.sign(gap) && Math.abs(contrib[x]) >= minor);
  const against = byWeight.filter((x) => Math.sign(contrib[x]) === -Math.sign(gap) && Math.abs(contrib[x]) >= minor);
  const head = `${a.name} est ${aLess ? "moins" : "plus"} fragile que ${b.name} (${fmt1(a.ivnc)} contre ${fmt1(b.ivnc)})`;
  const why = forGap.length
    ? `, surtout ${aLess ? "grâce à" : "à cause de"} : ${listAxes(forGap, labels)}`
    : "";
  const but = against.length
    ? `. ${aLess ? b.name : a.name} fait mieux sur : ${listAxes(against, labels)}`
    : "";
  return `${head}${why}${but}.`;
}

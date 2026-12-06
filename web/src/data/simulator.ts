// Pure lookups in simulator.json and reach.json. Nothing is optimised in the browser.
import type { Costs, CostScenario, Reach, Simulator, Strategy } from "./types";

export interface SimQuery { candidates?: string; T: number; weighting: string; N: number }
export interface SimResult {
  N: number;
  covered_pop: number; covered_vulnerable_pop: number; coverage_pct_pop: number; coverage_pct: number;
  site_ids: string[];
  naive: { strategy: Strategy; covered_pop: number }[];
  best_naive: { strategy: Strategy; covered_pop: number };
  gain: number;
  curve: number[];
}
export const NAIVE: Strategy[] = ["largest_towns", "capitals", "random"];

export function lookup(sim: Simulator, q: SimQuery): SimResult {
  const cand = q.candidates ?? "restricted";
  const block = sim.scenarios[cand]?.[String(q.T)]?.[q.weighting];
  if (!block) throw new Error(`no scenario ${cand}/${q.T}/${q.weighting}`);
  const N = Math.min(Math.max(1, Math.round(q.N)), sim.n_max);
  const i = N - 1;
  const m = block.mclp;
  const naive = NAIVE.map((s) => ({ strategy: s, covered_pop: block[s].covered_pop[i] }));
  const best = naive.reduce((a, b) => (b.covered_pop > a.covered_pop ? b : a));
  return {
    N,
    covered_pop: m.covered_pop[i],
    covered_vulnerable_pop: m.covered_vulnerable_pop[i],
    coverage_pct_pop: m.coverage_pct_pop[i],
    coverage_pct: m.coverage_pct[i],
    site_ids: m.site_ids?.[i] ?? [],
    naive,
    best_naive: best,
    gain: m.covered_pop[i] - best.covered_pop,
    curve: m.covered_pop,
  };
}

/** Demand indices reached within T minutes by any of the sites (union). */
export function reached(reach: Reach, siteIds: string[], T: number): Set<number> {
  const bucket = reach.T_values.indexOf(T);
  if (bucket < 0) throw new Error(`T=${T} not in reach.json`);
  const out = new Set<number>();
  for (const id of siteIds) {
    const s = reach.sites[id];
    if (!s) continue;
    for (let k = 0; k < s.d.length; k++) if (s.t[k] <= bucket) out.add(s.d[k]);
  }
  return out;
}

/** First N after which the next `window` centres together add less than
 *  `share` of the population reached at N max (marginal gains are noisy). */
export function elbow(curve: number[], share = 0.02, window = 3): number {
  const top = curve[curve.length - 1];
  for (let n = 1; n + window <= curve.length; n++)
    if (curve[n - 1 + window] - curve[n - 1] < share * top) return n;
  return curve.length;
}

/** Fewest centres a simple rule needs to reach at least as many people as ours
 *  with q.N centres; null when no rule gets there within n_max. */
export function matchN(sim: Simulator, q: SimQuery): { strategy: Strategy; N: number } | null {
  const r = lookup(sim, q);
  const block = sim.scenarios[q.candidates ?? "restricted"][String(q.T)][q.weighting];
  let best: { strategy: Strategy; N: number } | null = null;
  for (const s of NAIVE) {
    const i = block[s].covered_pop.findIndex((v) => v >= r.covered_pop);
    if (i >= 0 && (!best || i + 1 < best.N)) best = { strategy: s, N: i + 1 };
  }
  return best;
}

export interface CostResult {
  total: { low: number; high: number };
  perPerson: { low: number; high: number };
  /** False when no simple rule reaches as many people within n_max centres. */
  naiveMatches: boolean;
  /** Extra centres a simple rule needs for the same reach, and what they cost. */
  saving: { strategy: Strategy; naiveN: number; extra: number; low: number; high: number } | null;
}

/** Opening cost of N centres (no yearly running cost) and the saving against the simple rules. */
export function costFor(sim: Simulator, costs: Costs, scenario: CostScenario, q: SimQuery): CostResult {
  const r = lookup(sim, q);
  const { low, high } = costs.scenarios[scenario];
  const m = matchN(sim, q);
  const extra = m ? m.N - r.N : 0;
  return {
    total: { low: low * r.N, high: high * r.N },
    perPerson: { low: (low * r.N) / r.covered_pop, high: (high * r.N) / r.covered_pop },
    naiveMatches: m !== null,
    saving: m && extra > 0 ? { strategy: m.strategy, naiveN: m.N, extra, low: low * extra, high: high * extra } : null,
  };
}

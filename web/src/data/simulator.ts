// Pure lookups in simulator.json and reach.json. Nothing is optimised in the browser.
import type { Reach, Simulator, Strategy } from "./types";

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

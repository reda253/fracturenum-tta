// plan_website.md §8: the lookup must return the report's numbers.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { fold, search, top20Sentence, toCsv } from "./format";
import { buildCore } from "./load";
import { elbow, lookup, reached } from "./simulator";
import type { Commune, CommuneGeo, Kpis, Reach, Simulator, TypeProfile } from "./types";

const read = <T,>(name: string): T =>
  JSON.parse(readFileSync(new URL(`../../public/data/${name}`, import.meta.url), "utf-8")) as T;

const sim = read<Simulator>("simulator.json");
const reach = read<Reach>("reach.json");
const fixtures = JSON.parse(readFileSync(new URL("./__fixtures__/spot_cases.json", import.meta.url), "utf-8")) as {
  T: number; weighting: string; N: number; covered_pop: number; gain: number; best_naive: string;
}[];

describe("simulator lookup", () => {
  it("restricted, T=15, IVNC, N=10 matches the report: 72.0 % and +278 600", () => {
    const r = lookup(sim, { T: 15, weighting: "ivnc", N: 10 });
    expect(r.coverage_pct_pop).toBeCloseTo(72.0, 1);
    expect(r.gain).toBe(278_600);
    expect(r.best_naive.strategy).toBe("largest_towns");
    expect(r.site_ids).toHaveLength(10);
  });

  it.each(fixtures)("spot case T=$T $weighting N=$N", (f) => {
    const r = lookup(sim, f);
    expect(r.covered_pop).toBe(f.covered_pop);
    expect(r.gain).toBe(f.gain);
    expect(r.best_naive.strategy).toBe(f.best_naive);
  });

  it("clamps N to 1..n_max", () => {
    expect(lookup(sim, { T: 15, weighting: "ivnc", N: 99 }).N).toBe(sim.n_max);
    expect(lookup(sim, { T: 15, weighting: "ivnc", N: 0 }).N).toBe(1);
  });

  it("coverage grows with N and with T", () => {
    const a = lookup(sim, { T: 15, weighting: "population", N: 5 }).covered_pop;
    const b = lookup(sim, { T: 15, weighting: "population", N: 20 }).covered_pop;
    const c = lookup(sim, { T: 30, weighting: "population", N: 20 }).covered_pop;
    expect(b).toBeGreaterThan(a);
    expect(c).toBeGreaterThanOrEqual(b);
  });

  it("every chosen site has reach sets, and a larger T reaches at least as many settlements", () => {
    const r = lookup(sim, { T: 15, weighting: "ivnc", N: 10 });
    for (const id of r.site_ids) expect(reach.sites[id]).toBeDefined();
    expect(reached(reach, r.site_ids, 30).size).toBeGreaterThanOrEqual(reached(reach, r.site_ids, 15).size);
    expect(reached(reach, r.site_ids, 15).size).toBeGreaterThan(0);
  });

  it("finds an elbow inside the range", () => {
    const e = elbow(lookup(sim, { T: 15, weighting: "ivnc", N: 1 }).curve);
    expect(e).toBeGreaterThan(1);
    expect(e).toBeLessThanOrEqual(sim.n_max);
  });
});

describe("loaders and formatting", () => {
  it("builds the core data from the committed files", () => {
    const core = buildCore(
      read<{ communes: Commune[] }>("communes.json").communes,
      read<{ types: TypeProfile[] }>("types.json").types,
      read<Kpis>("kpis.json"),
      read<CommuneGeo>("communes.geojson"),
    );
    expect(core.communes).toHaveLength(146);
    expect(core.byCode.size).toBe(146);
    expect(core.types).toHaveLength(4);
  });

  it("rejects a malformed file", () => {
    expect(() => buildCore([], [], {} as Kpis, {} as CommuneGeo)).toThrow();
  });

  it("searches without accents or case", () => {
    const items = [{ name: "Chefchaouen" }, { name: "Tamorot" }, { name: "M'diq" }, { name: "Bab Taza" }];
    expect(search(items, "chefchaou")[0].name).toBe("Chefchaouen");
    expect(search(items, "TAMOROT")[0].name).toBe("Tamorot");
    expect(search(items, "mdiq")[0].name).toBe("M'diq");
    expect(fold("Tétouan")).toBe("tetouan");
  });

  it("says uncertainty in words", () => {
    expect(top20Sentence(0.9)).toBe("Parmi les 20 plus vulnérables dans 9 simulations sur 10");
    expect(top20Sentence(0)).toBeNull();
  });

  it("writes a semicolon CSV with quoting", () => {
    const csv = toCsv([{ a: "x;y", b: 2 }]);
    expect(csv.split("\n")[1]).toBe('"x;y";2');
  });
});

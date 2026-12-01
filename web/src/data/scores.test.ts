// Sector scores: ranks, classes and the gap breakdown read from the committed data.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { copy } from "../copy.fr";
import { AXES, axisRanks, contributions, explainGap, quintileClasses, scoreOf } from "./scores";
import type { Commune } from "./types";

const communes = (JSON.parse(
  readFileSync(new URL("../../public/data/communes.json", import.meta.url), "utf-8"),
) as { communes: Commune[] }).communes;
const byName = (n: string) => communes.find((c) => c.name === n)!;

describe("sector scores", () => {
  it("the global score is the mean of the 4 axes", () => {
    for (const c of communes) {
      const mean = AXES.reduce((s, a) => s + c.axes[a], 0) / 4 * 100;
      expect(Math.abs(mean - c.ivnc)).toBeLessThan(0.1);
    }
  });

  it("ranks each axis from 1 to 146, 1 = most fragile", () => {
    const ranks = axisRanks(communes);
    for (const a of AXES) {
      const r = communes.map((c) => ranks.get(c.code)![a]).sort((x, y) => x - y);
      expect(r).toEqual(Array.from({ length: communes.length }, (_, i) => i + 1));
      const first = communes.find((c) => ranks.get(c.code)![a] === 1)!;
      expect(first.axes[a]).toBe(Math.max(...communes.map((c) => c.axes[a])));
    }
    expect(ranks.get(byName("Martil").code)!.D).toBe(146);
  });

  it("splits a score into 5 classes of about the same size", () => {
    for (const key of ["ivnc", ...AXES] as const) {
      const { classOf, bounds } = quintileClasses(communes, key);
      const sizes = [1, 2, 3, 4, 5].map((k) => [...classOf.values()].filter((v) => v === k).length);
      sizes.forEach((n) => expect(n).toBeGreaterThanOrEqual(27));
      bounds.forEach((b, i) => i && expect(b.min).toBeGreaterThanOrEqual(bounds[i - 1].max));
    }
  });

  it("the global classes match the index's own classes", () => {
    const { classOf } = quintileClasses(communes, "ivnc");
    const same = communes.filter((c) => classOf.get(c.code) === c.ivnc_class).length;
    expect(same).toBeGreaterThanOrEqual(144);
  });
});

describe("why one commune is above another", () => {
  const martil = byName("Martil");
  const tanger = byName("Tanger");

  it("axis contributions add up to the gap of the global score", () => {
    const c = contributions(martil, tanger);
    const sum = AXES.reduce((s, a) => s + c[a], 0);
    expect(sum).toBeCloseTo(martil.ivnc - tanger.ivnc, 0);
    expect(c.A).toBeLessThan(-2.5);   // Martil's network is much better
    expect(c.C).toBeGreaterThan(1);   // Tanger lives better
  });

  it("writes the Martil / Tanger sentence", () => {
    const s = explainGap(martil, tanger, copy.axes);
    expect(s).toMatch(/^Martil est moins fragile que Tanger/);
    expect(s).toContain("grâce à : réseau et isolement");
    expect(s).toContain("Tanger fait mieux sur : conditions de vie");
  });

  it("reverses the sentence when the first commune is more fragile", () => {
    expect(explainGap(tanger, martil, copy.axes)).toMatch(/^Tanger est plus fragile que Martil.*à cause de/);
  });

  it("scoreOf reads 0-100 for both the global score and an axis", () => {
    expect(scoreOf(martil, "ivnc")).toBe(martil.ivnc);
    expect(scoreOf(martil, "A")).toBeCloseTo(martil.axes.A * 100, 6);
  });
});

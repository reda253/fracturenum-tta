// 6.5 Simulateur: « Où ouvrir les centres de proximité ? » (/simulateur), the pitch demo.
// Pure lookup in simulator.json; the map colours the settlements reached (reach.json).
import { motion } from "motion/react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { MarginalCurve } from "../components/charts";
import { CoverageBars } from "../components/CoverageBars";
import { Drawer, HowButton } from "../components/Drawer";
import { FilterBar } from "../components/FilterBar";
import { Legend } from "../components/MapLegend";
import { PillTabs } from "../components/PillTabs";
import { Slider } from "../components/Slider";
import { useToast } from "../components/Toast";
import { Skeleton } from "../components/ui";
import { downloadText, fmtInt, fmtMadParts, fmtMadRange, fmtPop, fmtPopSigned, toCsv } from "../data/format";
import { loadCosts, loadPmedian, loadSimMap, loadSimNumbers, useLoad, type SimNumbers } from "../data/load";
import { costFor, elbow, lookup, reached } from "../data/simulator";
import type { CostScenario } from "../data/types";
import { useMapView, type MapView } from "../map/MapProvider";
import { C } from "../map/style";
import { item, list } from "../motion/variants";

const T_OPTIONS = [15, 30] as const;

function useSimParams(sim: SimNumbers | null) {
  const [params, setParams] = useSearchParams();
  const d = sim?.simulator.default;
  const N = Number(params.get("n") ?? d?.N ?? 10);
  const T = Number(params.get("t") ?? d?.T ?? 15);
  const w = params.get("p") === "population" ? "population" : "ivnc";
  const o = params.get("o") === "pmedian" ? "pmedian" : "mclp";
  const c: CostScenario = params.get("c") === "existing" ? "existing" : "new";
  const set = (k: string, v: string | number) => {
    const next = new URLSearchParams(params);
    next.set(k, String(v));
    setParams(next, { replace: true });
  };
  const setObjective = (v: string) => {
    const next = new URLSearchParams(params);
    next.set("o", v);
    if (v === "pmedian") next.set("n", String(N >= 15 ? 20 : 10));
    setParams(next, { replace: true });
  };
  return { N, T, w, o, c, set, setObjective };
}

export default function Simulateur() {
  const sim = useLoad(loadSimNumbers);
  const pm = useLoad(loadPmedian);
  const geo = useLoad(loadSimMap);
  const { byCode } = useCore();
  const costs = useLoad(loadCosts);
  const { N, T, w, o, c, set, setObjective } = useSimParams(sim);
  const [how, setHow] = useState(false);
  const toast = useToast();

  const result = useMemo(() => (sim ? lookup(sim.simulator, { T, weighting: w, N }) : null), [sim, T, w, N]);
  const Np = o === "pmedian" ? (N >= 15 ? 20 : 10) : N;
  const pmRow = o === "pmedian" && pm ? pm.rows.find((r) => r.weighting === w && r.N === Np) ?? null : null;
  const siteIds = useMemo(() => (pmRow ? pmRow.site_ids : result?.site_ids ?? []), [pmRow, result]);
  const mapT = o === "pmedian" ? 15 : T;
  const reach = useMemo(
    () => (geo && siteIds.length ? reached(geo.reach, siteIds, mapT) : new Set<number>()),
    [geo, siteIds, mapT],
  );
  const cost = useMemo(
    () => (sim && costs ? costFor(sim.simulator, costs, c, { T, weighting: w, N }) : null),
    [sim, costs, c, T, w, N],
  );
  const elbowN = useMemo(() => (result ? elbow(result.curve) : 10), [result]);
  const siteRows = useMemo(() => {
    if (!geo || !result) return [];
    const ids = new Set(siteIds);
    return geo.sites.features.filter((f) => ids.has(f.properties.site_id)).map((f) => f.properties);
  }, [geo, siteIds]);

  const view = useMemo<MapView>(() => ({
    mode: "sim",
    camera: "region",
    padding: { top: 90, bottom: 40, left: 340, right: 420 },
    sim: geo && siteIds.length ? { siteIds, reached: reach, sites: geo.sites, demand: geo.demand } : null,
    tooltip: (code) => {
      const c = byCode.get(code);
      return c ? { title: c.name, lines: [c.province, copy.score(c.ivnc)] } : null;
    },
  }), [geo, siteIds, reach, byCode]);
  useMapView(view);

  const exportSites = () => {
    downloadText(`centres_${o}_N${Np}_T${mapT}_${w}.csv`, toCsv(siteRows.map((s) => ({
      site_id: s.site_id, nom: s.name, type: s.class, commune: s.commune, code_commune: s.code_commune,
    }))));
    toast(copy.site.csvDone);
  };

  const names = sim?.simulator.strategies;
  return (
    <>
      <FilterBar title={copy.simulateur.title} />
      <div className="pointer-events-none relative flex min-h-0 flex-1 justify-between gap-4 p-4 max-md:pointer-events-auto max-md:mt-[38vh] max-md:flex-col max-md:overflow-y-auto max-md:bg-bg max-md:pb-6">
        <motion.aside variants={item} initial="hidden" animate="shown"
                      className="card pointer-events-auto flex w-[300px] shrink-0 max-md:w-full flex-col gap-6 self-start">
          <div className="flex flex-col gap-2">
            <h2 className="text-label font-medium">{copy.simulateur.objective}</h2>
            <PillTabs label={copy.simulateur.objective} value={o} onChange={setObjective}
                      options={[{ value: "mclp", label: copy.simulateur.oCoverage },
                                { value: "pmedian", label: copy.simulateur.oDistance }]} />
          </div>
          {o === "pmedian" ? (
            <div className="flex flex-col gap-2">
              <h2 className="text-label font-medium">{copy.simulateur.nShort}</h2>
              <PillTabs label={copy.simulateur.nShort} value={Np} onChange={(v) => set("n", v)}
                        options={[{ value: 10, label: "10" }, { value: 20, label: "20" }]} />
            </div>
          ) : (
            <>
              <div>
                <h2 className="text-label font-medium">{copy.simulateur.n}</h2>
                <Slider value={N} onChange={(v) => set("n", v)} max={sim?.simulator.n_max ?? 30} label={copy.simulateur.n} />
              </div>
              <div className="flex flex-col gap-2">
                <h2 className="text-label font-medium">{copy.simulateur.t}</h2>
                <PillTabs label={copy.simulateur.t} value={T} onChange={(v) => set("t", v)}
                          options={T_OPTIONS.map((t) => ({ value: t, label: copy.simulateur.tMin(t) }))} />
              </div>
            </>
          )}
          <div className="flex flex-col gap-2">
            <h2 className="text-label font-medium">{copy.simulateur.priority}</h2>
            <PillTabs label={copy.simulateur.priority} value={w} onChange={(v) => set("p", v)}
                      options={[{ value: "ivnc", label: copy.simulateur.pVuln }, { value: "population", label: copy.simulateur.pAll }]} />
          </div>
          <HowButton onClick={() => setHow(true)} />
          <Legend title={copy.simulateur.legend} items={[
            { color: C.accent, label: copy.simulateur.legendSite, round: true },
            { color: C.vuln[3], label: copy.simulateur.legendReached, round: true },
            { color: "#C9CDCB", label: copy.simulateur.legendNot, round: true },
          ]} />
        </motion.aside>

        <motion.aside variants={list} initial="hidden" animate="shown"
                      className="pointer-events-auto flex max-h-full w-[380px] shrink-0 max-md:w-full flex-col gap-4 overflow-y-auto pb-6 max-md:max-h-none max-md:overflow-visible">
          {!result || !names || (o === "pmedian" && !pmRow) ? (
            <div className="card flex flex-col gap-4"><Skeleton style={{ height: 64 }} /><Skeleton style={{ height: 120 }} /><Skeleton style={{ height: 160 }} /></div>
          ) : (
            <>
              {pmRow ? (
                <motion.section variants={item} className="card">
                  <AnimatedNumber value={pmRow.mean_min} mode="subtle"
                                  format={(v) => `${v.toFixed(1)} min`}
                                  className="text-display font-light tracking-tight" />
                  <p className="text-body">{copy.simulateur.meanMin}</p>
                  <p className="mt-2 text-label text-muted">
                    {copy.simulateur.pmedianCoverage(pmRow.coverage15_pop_pct.toFixed(1))}
                  </p>
                </motion.section>
              ) : (
                <motion.section variants={item} className="card">
                  <AnimatedNumber value={result.covered_pop} mode="subtle" format={fmtPop} className="text-display font-light tracking-tight" />
                  <p className="text-body">{copy.simulateur.reached(T)}</p>
                  <p className="mt-2 text-label text-muted">
                    {copy.simulateur.vulnerable(fmtInt(result.covered_vulnerable_pop))}
                  </p>
                  <p className="mt-3 rounded-xl bg-accent-soft px-3 py-2 text-label text-accent">
                    <AnimatedNumber value={result.gain} format={fmtPopSigned} className="font-medium" />{" "}
                    {copy.simulateur.gain(names[result.best_naive.strategy])}
                  </p>
                </motion.section>
              )}
              {pmRow ? (
                <motion.section variants={item} className="card">
                  <h2 className="mb-3 text-label font-medium">{copy.simulateur.compareTitle}</h2>
                  <p className="text-body">{copy.simulateur.shared(pmRow.shared_with_mclp)}</p>
                  <p className="mt-2 text-label text-muted">
                    {copy.simulateur.pmedianCompare(pmRow.mclp_mean_min.toFixed(1), pmRow.mclp_coverage15_pop_pct.toFixed(1))}
                  </p>
                  <p className="mt-2 text-caption text-muted">
                    {copy.simulateur.pmedianReached(pmRow.mean_min_common.toFixed(1), pmRow.mclp_mean_min_common.toFixed(1), pmRow.common_pop_pct.toFixed(0))}
                  </p>
                  <p className="mt-3 rounded-xl bg-accent-soft px-3 py-2 text-caption text-accent">
                    {copy.simulateur.compareNote}
                  </p>
                </motion.section>
              ) : (
                <>
                  <motion.section variants={item} className="card">
                    <h2 className="mb-3 text-label font-medium">{copy.simulateur.bars}</h2>
                    <CoverageBars rows={[
                      { label: names.mclp, value: result.covered_pop, ours: true },
                      ...result.naive.map((n) => ({ label: names[n.strategy], value: n.covered_pop })),
                    ]} />
                  </motion.section>
                  <motion.section variants={item} className="card">
                    <h2 className="text-label font-medium">{copy.simulateur.curve}</h2>
                    <MarginalCurve curve={result.curve} N={N} elbowN={elbowN} />
                  </motion.section>
                  <motion.section variants={item} className="card" aria-label={copy.simulateur.costTitle}>
                    <h2 className="mb-3 text-label font-medium">{copy.simulateur.costTitle}</h2>
                    <PillTabs label={copy.simulateur.costScenario} value={c} onChange={(v) => set("c", v)}
                              options={[{ value: "new", label: copy.simulateur.costNew },
                                        { value: "existing", label: copy.simulateur.costExisting }]} />
                    {!cost || !costs ? <Skeleton style={{ height: 96 }} className="mt-3" /> : (
                      <>
                        <p className="mt-3 text-display font-light tracking-tight">{fmtMadParts(cost.total.low, cost.total.high).num}</p>
                        <p className="text-body">{copy.simulateur.costTotal(fmtMadParts(cost.total.low, cost.total.high).unit, result.N)}</p>
                        <p className="mt-2 text-label text-muted">
                          {copy.simulateur.costPerPerson(fmtMadRange(cost.perPerson.low, cost.perPerson.high))}
                        </p>
                        {(cost.saving || !cost.naiveMatches) && (
                          <p className="mt-3 rounded-xl bg-accent-soft px-3 py-2 text-label text-accent">
                            {cost.saving
                              ? copy.simulateur.costSaving(names[cost.saving.strategy], cost.saving.naiveN, cost.saving.extra,
                                  fmtMadRange(cost.saving.low, cost.saving.high))
                              : copy.simulateur.costNoMatch(sim!.simulator.n_max)}
                          </p>
                        )}
                        <p className="mt-2 text-caption text-muted">{copy.simulateur.costNote(costs.scenarios[c].n_sources)}</p>
                      </>
                    )}
                  </motion.section>
                </>
              )}
              <motion.section variants={item} className="card">
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="text-label font-medium">{copy.simulateur.sites} <span className="num text-muted">({siteRows.length})</span></h2>
                  <button type="button" onClick={exportSites} className="learn-more text-caption">{copy.simulateur.exportCsv}</button>
                </div>
                <ol className="flex flex-col gap-1.5">
                  {siteRows.map((s) => (
                    <li key={s.site_id} className="text-caption">
                      <span className="block truncate font-medium text-ink">{s.name}</span>
                      <span className="text-muted">{s.class} · {s.commune}</span>
                    </li>
                  ))}
                </ol>
              </motion.section>
            </>
          )}
        </motion.aside>
      </div>
      <Drawer open={how} onClose={() => setHow(false)}>
        {copy.simulateur.how.map((l) => <p key={l}>{l}</p>)}
      </Drawer>
    </>
  );
}

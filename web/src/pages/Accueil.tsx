// 6.1 Accueil: « La fracture numérique en un coup d'œil » (/), with the Tizi splash screen.
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate, useSearchParams } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { CommuneCard } from "../components/CommuneCard";
import { Drawer, HowButton } from "../components/Drawer";
import { FilterBar, QuerySelect, useQueryParam } from "../components/FilterBar";
import { KpiCard } from "../components/KpiCard";
import { IvncLegend, Legend } from "../components/MapLegend";
import { PillTabs } from "../components/PillTabs";
import { RankList } from "../components/RankList";
import { TiziLockup } from "../components/TiziLogo";
import { Chevron } from "../components/ui";
import { fmtDec, fmtInt, fmtPop } from "../data/format";
import { AXES, axisRanks, quintileClasses, rankOf, scoreOf, type ScoreKey } from "../data/scores";
import type { Axis, Commune } from "../data/types";
import { useMapCtx, useMapView, type MapView } from "../map/MapProvider";
import { C, TYPE_COLORS } from "../map/style";
import { EASE_OUT, item, list, panel } from "../motion/variants";

const INTRO_KEY = "fracturenum-intro-seen";
const LOGO_MS = 2600; // the lockup animation (TiziLockup) ends at ~2.45 s

/** Splash screen (DESIGN §7.3, revised): the Tizi logo builds itself and the
 *  name slides out; then the splash fades, the communes fill from the coast to
 *  the Rif and the camera flies in. Once per session, skippable. */
function Splash({ onDone }: { onDone: () => void }) {
  const { reveal, setHiddenAll, fly, ready } = useMapCtx();
  const { communes } = useCore();
  const [logoDone, setLogoDone] = useState(false);
  const [phase, setPhase] = useState<"logo" | "map" | "done">("logo");
  const timers = useRef<number[]>([]);
  const finished = useRef(false);
  const prepared = useRef(false);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;
  const at = (ms: number, fn: () => void) => timers.current.push(window.setTimeout(fn, ms));

  const finish = useCallback(() => {
    if (finished.current) return;
    finished.current = true;
    timers.current.forEach(clearTimeout);
    setHiddenAll(false);
    sessionStorage.setItem(INTRO_KEY, "1");
    setPhase("done");
    doneRef.current();
  }, [setHiddenAll]);
  const skip = useCallback(() => { fly("region", { duration: 400 }); finish(); }, [fly, finish]);

  useEffect(() => {
    const t = window.setTimeout(() => setLogoDone(true), LOGO_MS);
    window.addEventListener("keydown", skip, { once: true });
    return () => { clearTimeout(t); window.removeEventListener("keydown", skip); };
  }, [skip]);

  // behind the splash: hide the communes and put the camera on the coast
  useEffect(() => {
    if (!ready || prepared.current) return;
    prepared.current = true;
    setHiddenAll(true);
    fly("coast", { duration: 0, pitch: 30 });
  }, [ready, setHiddenAll, fly]);

  useEffect(() => {
    if (!logoDone || !ready || finished.current) return;
    setPhase("map");
    const order = [...communes].sort((x, y) => x.ivnc - y.ivnc).map((c) => c.code); // coast -> Rif
    at(200, () => { void reveal(order, 8); });
    at(700, () => fly("region", { duration: 1100 }));
    at(1800, finish);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [logoDone, ready]);

  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  return createPortal(
    <AnimatePresence>
      {phase === "logo" && (
        <motion.div
          key="splash"
          role="dialog"
          aria-label={copy.brand.name}
          className="fixed inset-0 z-[70] flex items-center justify-center bg-bg"
          onClick={skip}
          exit={{ opacity: 0, transition: { duration: 0.6, ease: EASE_OUT } }}
        >
          <button type="button" onClick={(e) => { e.stopPropagation(); skip(); }}
                  className="absolute right-6 top-6 rounded-full bg-surface px-4 py-1.5 text-label font-medium shadow-card">
            {copy.intro.skip}
          </button>
          <TiziLockup size={112} animated tagline={copy.brand.tagline} />
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export default function Accueil() {
  const { communes, kpis, types, byCode } = useCore();
  const reduce = useReducedMotion();
  const navigate = useNavigate();
  const province = useQueryParam("province");
  const [params, setParams] = useSearchParams();
  const rawScore = params.get("score");
  const axis: Axis | null = AXES.includes(rawScore as Axis) ? (rawScore as Axis) : null;
  const scoreKey: ScoreKey = axis ?? "ivnc";
  const setScore = (v: ScoreKey) => {
    const next = new URLSearchParams(params);
    if (v === "ivnc") next.delete("score"); else next.set("score", v);
    setParams(next, { replace: true });
  };
  const ranks = useMemo(() => axisRanks(communes), [communes]);
  const classes = useMemo(() => quintileClasses(communes, scoreKey), [communes, scoreKey]);
  const [selected, setSelected] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const [how, setHow] = useState(false);
  const [table, setTable] = useState(false);
  const [intro, setIntro] = useState(() => !reduce && !sessionStorage.getItem(INTRO_KEY));

  const top10 = useMemo(
    () => communes.filter((c) => !province || c.province === province)
      .sort((x, y) => rankOf(x, scoreKey, ranks) - rankOf(y, scoreKey, ranks)).slice(0, 10),
    [communes, province, scoreKey, ranks],
  );
  const provinces = useMemo(() => [...new Set(communes.map((c) => c.province))].sort(), [communes]);

  const view = useMemo<MapView>(() => ({
    mode: "ivnc",
    score: axis,
    camera: intro ? "keep" : "region",
    padding: { top: 70, bottom: 330, left: 40, right: selected ? 400 : 40 },
    province,
    selected,
    highlight: hover,
    onSelect: setSelected,
    tooltip: (code) => {
      const c = byCode.get(code);
      if (!c) return null;
      return axis
        ? { title: c.name, lines: [`${copy.axes[axis]} : ${copy.score(scoreOf(c, axis))}`,
                                   copy.accueil.rankAxis(ranks.get(c.code)![axis], copy.axes[axis])] }
        : { title: c.name, lines: [copy.score(c.ivnc), copy.card.rank(c.rank)] };
    },
  }), [intro, province, selected, hover, byCode, axis, ranks]);
  useMapView(view);

  const sel = selected ? byCode.get(selected) : undefined;
  const maxPop = Math.max(...types.map((t) => t.population));

  return (
    <>
      {intro && <Splash onDone={() => setIntro(false)} />}
      {!intro && (
        <>
          <FilterBar title={copy.accueil.title}>
            <QuerySelect param="province" label={copy.site.province} options={provinces} allLabel={copy.site.allProvinces} />
            <div className="flex items-center gap-2">
              <span className="hidden text-label text-muted xl:inline">{copy.accueil.scoreLabel}</span>
              <div className="w-[640px] max-xl:w-[560px] [&_button]:whitespace-nowrap">
                <PillTabs<ScoreKey> label={copy.accueil.scoreLabel} value={scoreKey} onChange={setScore}
                                    options={[{ value: "ivnc", label: copy.accueil.scoreGlobal },
                                              ...AXES.map((a) => ({ value: a as ScoreKey, label: copy.axes[a] }))]} />
              </div>
            </div>
          </FilterBar>

          <div className="pointer-events-none relative min-h-0 flex-1 max-md:pointer-events-auto max-md:mt-[38vh] max-md:flex-col max-md:overflow-y-auto max-md:bg-bg max-md:pb-6">
            <motion.div variants={panel} initial="hidden" animate="shown"
                        className="absolute left-6 top-4 flex flex-col items-start gap-2 max-md:static max-md:flex-row max-md:flex-wrap max-md:p-4">
              {axis
                ? <Legend title={copy.accueil.legendAxis(copy.axes[axis])} items={classes.bounds.map((b, i) => ({
                    color: C.vuln[i], label: `${copy.levels[i]} (${fmtDec(b.min, 0)}–${fmtDec(b.max, 0)})`,
                  }))} />
                : <IvncLegend kpis={kpis} />}
              <button type="button" onClick={() => setTable(true)}
                      className="pointer-events-auto rounded-full bg-surface px-3 py-1 text-caption font-medium shadow-card hover:bg-accent-soft">
                {copy.site.seeTable}
              </button>
            </motion.div>

            <div className="absolute right-6 top-4 z-10 max-md:static max-md:px-4">
              <AnimatePresence mode="wait">
                {sel && <CommuneCard key={sel.code} commune={sel} type={types.find((t) => t.type === sel.type)}
                                     onClose={() => setSelected(null)} />}
              </AnimatePresence>
            </div>

            <motion.div variants={list} initial="hidden" animate="shown"
                        className="absolute inset-x-6 bottom-6 flex items-end gap-4 overflow-x-auto pb-1 max-md:static max-md:flex-col max-md:items-stretch max-md:overflow-visible max-md:p-4">
              <motion.section variants={item} className="card pointer-events-auto w-[440px] shrink-0 max-md:w-full !p-5">
                <motion.div variants={list} className="grid grid-cols-2 gap-x-6 gap-y-3">
                  <KpiCard value={kpis.high_vuln_communes} label={copy.accueil.kpiHigh} />
                  <KpiCard value={kpis.high_vuln_population} format={fmtPop} label={copy.accueil.kpiPop} delay={0.05} />
                  <KpiCard value={kpis.province_gap} format={(n) => fmtDec(n, 0)} delay={0.1}
                           label={copy.accueil.kpiGap(kpis.province_most.name, kpis.province_least.name)} />
                  <KpiCard value={kpis.gender_gap_pts} label={copy.accueil.kpiGender} format={(n) => fmtDec(n, 1)} delay={0.15} />
                </motion.div>
                <div className="mt-3"><HowButton onClick={() => setHow(true)} /></div>
              </motion.section>

              <motion.section variants={item} className="card pointer-events-auto w-[400px] shrink-0 max-md:w-full !p-5">
                <h2 className="mb-2 text-label font-medium">{axis ? copy.accueil.top10Axis(copy.axes[axis]) : copy.accueil.top10}</h2>
                <RankList communes={top10} onHover={setHover} selected={selected}
                          onOpen={(code) => setSelected(code)}
                          value={(c) => scoreOf(c, scoreKey)} level={(c) => classes.classOf.get(c.code)!} />
              </motion.section>

              <motion.section variants={item} className="card pointer-events-auto w-[340px] shrink-0 max-md:w-full !p-5">
                <h2 className="mb-3 text-label font-medium">{copy.accueil.byType}</h2>
                <ul className="flex flex-col gap-3">
                  {types.map((t) => (
                    <li key={t.type}>
                      <div className="flex justify-between gap-2 text-caption">
                        <span className="truncate font-medium">{t.label}</span>
                        <span className="num shrink-0 text-muted">{t.n_communes} · {fmtInt(t.population)}</span>
                      </div>
                      <div className="mt-1 h-2 overflow-hidden rounded-full bg-bg">
                        <motion.div className="h-full origin-left rounded-full" style={{ background: TYPE_COLORS[t.type - 1] }}
                                    initial={reduce ? false : { scaleX: 0 }} animate={{ scaleX: t.population / maxPop }}
                                    transition={{ duration: 0.7, ease: EASE_OUT, delay: 0.2 + t.type * 0.05 }} />
                      </div>
                    </li>
                  ))}
                </ul>
                <Link to="/profils" className="learn-more mt-4 text-label">{copy.intro.cta} <Chevron /></Link>
              </motion.section>
            </motion.div>
          </div>
        </>
      )}

      <Drawer open={how} onClose={() => setHow(false)}>
        {copy.accueil.how.map((l) => <p key={l}>{l}</p>)}
      </Drawer>
      <Drawer open={table} onClose={() => setTable(false)} title={copy.accueil.tableTitle} wide>
        <RankingTable communes={communes.filter((c) => !province || c.province === province)} ranks={ranks}
                      initialSort={scoreKey} onOpen={(code) => navigate(`/commune/${code}`)} />
      </Drawer>
    </>
  );
}

/** The communes with the global score and the 4 sector scores, each with its rank. */
function RankingTable({ communes, ranks, initialSort, onOpen }: {
  communes: Commune[]; ranks: Map<string, Record<Axis, number>>; initialSort: ScoreKey;
  onOpen: (code: string) => void;
}) {
  const [sort, setSort] = useState<ScoreKey>(initialSort);
  const rows = useMemo(
    () => [...communes].sort((x, y) => rankOf(x, sort, ranks) - rankOf(y, sort, ranks)),
    [communes, sort, ranks],
  );
  const cols: ScoreKey[] = ["ivnc", ...AXES];
  const head = (k: ScoreKey) => (k === "ivnc" ? copy.accueil.scoreGlobal : copy.axes[k]);
  return (
    <>
      <p className="mb-3 text-caption text-muted">{copy.accueil.tableHint}</p>
      <div className="overflow-x-auto">
        <table className="w-full text-label" data-testid="ranking-table">
          <thead>
            <tr className="text-left text-caption text-muted">
              <th className="pr-2">#</th>
              <th>{copy.accueil.tableCommune}</th>
              {cols.map((k) => (
                <th key={k} className="whitespace-nowrap px-1 text-right" aria-sort={sort === k ? "ascending" : "none"}>
                  <button type="button" onClick={() => setSort(k)}
                          className={`rounded px-1 hover:text-accent ${sort === k ? "font-medium text-accent" : ""}`}>
                    {head(k)}{sort === k ? " ▾" : ""}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.code} className="border-t border-line">
                <td className="num py-1 pr-2 text-muted">{rankOf(c, sort, ranks)}</td>
                <td className="max-w-[160px]">
                  <button type="button" className="block max-w-full truncate text-left hover:text-accent"
                          onClick={() => onOpen(c.code)}>{c.name}</button>
                  <span className="block truncate text-caption text-muted">{c.province}</span>
                </td>
                {cols.map((k) => (
                  <td key={k} className={`num whitespace-nowrap px-1 text-right ${sort === k ? "font-medium" : ""}`}>
                    {Math.round(scoreOf(c, k))}
                    <span className="text-caption text-muted"> · {rankOf(c, k, ranks)}ᵉ</span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

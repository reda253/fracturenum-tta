// 6.2 Ma commune: « Où en est ma commune ? » (/commune/:code).
import { AnimatePresence, motion } from "motion/react";
import { useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { AxisRadar } from "../components/charts";
import { CommuneCard } from "../components/CommuneCard";
import { FilterBar } from "../components/FilterBar";
import { CompareGap, ScoreBreakdown } from "../components/ScoreBreakdown";
import { Badge } from "../components/ui";
import { fmtDec, fold, search } from "../data/format";
import { axisRanks } from "../data/scores";
import type { Axis, Commune } from "../data/types";
import { useMapView, type MapView } from "../map/MapProvider";
import { item, list } from "../motion/variants";

const AXES: Axis[] = ["A", "B", "C", "D"];
const median = (xs: number[]) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

function SearchBox({ communes, onPick, id = "commune-search", label = copy.commune.search,
  placeholder = copy.commune.searchPh, bare = false }: {
  communes: Commune[]; onPick: (c: Commune) => void; id?: string; label?: string; placeholder?: string;
  bare?: boolean;   // inside another card: no card of its own
}) {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const hits = useMemo(() => search(communes, q), [communes, q]);
  return (
    <div className={bare ? "relative" : "card pointer-events-auto relative !p-4"}>
      <label className="text-label font-medium" htmlFor={id}>{label}</label>
      <input
        id={id}
        type="search"
        autoComplete="off"
        value={q}
        placeholder={placeholder}
        onChange={(e) => { setQ(e.target.value); setActive(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          if (e.key === "Enter" && hits[active]) { onPick(hits[active]); setQ(""); }
        }}
        role="combobox"
        aria-expanded={hits.length > 0}
        aria-controls={`${id}-hits`}
        className="mt-2 w-full rounded-[12px] border border-line bg-bg px-3 py-2 text-body outline-none focus:border-accent"
      />
      {fold(q) && (
        <ul id={`${id}-hits`} role="listbox" className="mt-2 flex flex-col">
          {hits.map((c, i) => (
            <li key={c.code} role="option" aria-selected={i === active}>
              <button type="button" onClick={() => { onPick(c); setQ(""); }}
                      className={`flex w-full justify-between rounded-lg px-2 py-1.5 text-left text-label ${i === active ? "bg-accent-soft" : "hover:bg-bg"}`}>
                <span>{c.name}</span><span className="text-muted">{c.province}</span>
              </button>
            </li>
          ))}
          {!hits.length && <li className="px-2 py-1.5 text-label text-muted">{copy.commune.noResult}</li>}
        </ul>
      )}
    </div>
  );
}

function BeforeAfter({ label, before, after }: { label: string; before: number | null; after: number | null }) {
  if (before == null || after == null) return null;
  const max = Math.max(before, after, 1);
  return (
    <div>
      <p className="mb-1 text-caption text-muted">{label}</p>
      {[["2014", before], ["2024", after]].map(([y, v]) => (
        <div key={y as string} className="grid grid-cols-[40px_1fr_48px] items-center gap-2 text-caption">
          <span className="num text-muted">{y}</span>
          <span className="h-2 overflow-hidden rounded-full bg-bg">
            <motion.span className="block h-full origin-left rounded-full"
                         style={{ background: y === "2024" ? "var(--vuln-4)" : "#B9BEBC" }}
                         initial={{ scaleX: 0 }} animate={{ scaleX: (v as number) / max }}
                         transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }} />
          </span>
          <span className="num text-right">{fmtDec(v as number, 1)} %</span>
        </div>
      ))}
    </div>
  );
}

export default function MaCommune() {
  const { code } = useParams();
  const navigate = useNavigate();
  const { communes, byCode, types } = useCore();
  const c = code ? byCode.get(code) : undefined;
  const [params, setParams] = useSearchParams();
  const vs = params.get("vs");
  const other = vs && vs !== code ? byCode.get(vs) : undefined;
  const setVs = (k: string | null) => {
    const next = new URLSearchParams(params);
    if (k) next.set("vs", k); else next.delete("vs");
    setParams(next, { replace: true });
  };
  const ranks = useMemo(() => axisRanks(communes), [communes]);
  const type = c ? types.find((t) => t.type === c.type) : undefined;
  const med = useMemo(() => Object.fromEntries(AXES.map((a) => [a, median(communes.map((x) => x.axes[a]))])) as Record<Axis, number>, [communes]);
  const neighbours = useMemo(
    () => (c ? communes.filter((x) => x.type === c.type && x.province === c.province && x.code !== c.code).slice(0, 5) : []),
    [c, communes],
  );

  const view = useMemo<MapView>(() => ({
    mode: "ivnc",
    camera: "region",
    padding: { top: 90, bottom: 60, left: 460, right: 580 },
    selected: c?.code ?? null,
    highlight: other?.code ?? null,
    onSelect: (k) => navigate(`/commune/${k}`),
    tooltip: (k) => {
      const x = byCode.get(k);
      return x ? { title: x.name, lines: [copy.score(x.ivnc)] } : null;
    },
  }), [c, other, navigate, byCode]);
  useMapView(view);

  return (
    <>
      <FilterBar title={c ? `${copy.nav.commune} · ${c.name}` : copy.commune.title} />
      <div className="pointer-events-none relative flex min-h-0 flex-1 justify-between gap-4 overflow-hidden p-4 max-md:pointer-events-auto max-md:mt-[38vh] max-md:flex-col max-md:overflow-y-auto max-md:bg-bg max-md:pb-6">
        <div className="flex w-[420px] shrink-0 max-md:w-full flex-col gap-4 overflow-y-auto max-md:overflow-visible">
          <SearchBox communes={communes} onPick={(x) => navigate(`/commune/${x.code}`)} />
          <AnimatePresence mode="wait">
            {c ? <CommuneCard key={c.code} commune={c} type={type} large showLink={false} />
               : <p key="empty" className="card pointer-events-auto text-muted">{copy.commune.empty}</p>}
          </AnimatePresence>
        </div>
        {c && (
          <motion.div key={c.code} variants={list} initial="hidden" animate="shown"
                      className="pointer-events-auto flex w-[540px] shrink-0 max-md:w-full flex-col gap-4 overflow-y-auto pb-20 max-md:max-h-none max-md:overflow-visible">
            <motion.section variants={item} className="card">
              <h2 className="mb-2 text-label font-medium">{copy.commune.why}</h2>
              <ScoreBreakdown commune={c} ranks={ranks.get(c.code)!} />
            </motion.section>
            <motion.section variants={item} className="card flex flex-col gap-3">
              <SearchBox communes={communes.filter((x) => x.code !== c.code)} onPick={(x) => setVs(x.code)} bare
                         id="compare-search" label={copy.commune.compare} placeholder={copy.commune.comparePh} />
              {other && (
                <>
                  <CompareGap a={c} b={other} />
                  <button type="button" onClick={() => setVs(null)}
                          className="self-start text-caption text-muted underline hover:text-accent">{copy.commune.compareClear}</button>
                </>
              )}
            </motion.section>
            <motion.section variants={item} className="card">
              <h2 className="text-label font-medium">{copy.commune.radar}</h2>
              <AxisRadar values={c.axes} median={med} name={c.name} />
            </motion.section>
            <motion.section variants={item} className="card">
              <h2 className="mb-3 text-label font-medium">{copy.commune.indicators}</h2>
              <ul className="flex flex-col gap-2.5">
                {c.indicators.map((i) => (
                  <li key={i.key} className="flex items-baseline justify-between gap-3 text-label">
                    <span>
                      <span className="num font-medium">{fmtDec(i.value, Number.isInteger(i.value) ? 0 : 1)}</span>{" "}
                      <span className="text-muted">{i.unit}</span> · {i.label_fr}
                    </span>
                    <Badge tone={i.status === "observé" ? "accent" : "neutral"}>{copy.commune.status[i.status]}</Badge>
                  </li>
                ))}
              </ul>
            </motion.section>
            <motion.section variants={item} className="card flex flex-col gap-3">
              <h2 className="text-label font-medium">{copy.commune.history}</h2>
              <BeforeAfter label={copy.commune.historyComm} before={c.history.comm_deprived_2014} after={c.history.comm_deprived_2024} />
              <BeforeAfter label={copy.commune.historyPoverty} before={c.history.poverty_2014} after={c.history.poverty_2024} />
            </motion.section>
            {neighbours.length > 0 && (
              <motion.section variants={item} className="card">
                <h2 className="mb-2 text-label font-medium">{copy.commune.neighbours}</h2>
                <div className="flex flex-wrap gap-2">
                  {neighbours.map((n) => (
                    <button key={n.code} type="button" onClick={() => navigate(`/commune/${n.code}`)}
                            className="rounded-full border border-line px-3 py-1 text-caption hover:bg-accent-soft">{n.name}</button>
                  ))}
                </div>
              </motion.section>
            )}
          </motion.div>
        )}
      </div>
    </>
  );
}

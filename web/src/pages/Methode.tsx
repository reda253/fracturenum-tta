// 6.6 Méthode et données (/methode). The only page where technical vocabulary is allowed.
import { motion } from "motion/react";
import { useMemo } from "react";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { AccordionItem } from "../components/Accordion";
import { Scatter } from "../components/charts";
import { FilterBar } from "../components/FilterBar";
import { Skeleton } from "../components/ui";
import { fmtDec, fmtMad } from "../data/format";
import { AXES } from "../data/scores";
import type { Axis } from "../data/types";
import { loadCosts, loadValidation, useLoad } from "../data/load";
import { useMapView, type MapView } from "../map/MapProvider";
import { item, list } from "../motion/variants";

const dec2 = (n: number) => fmtDec(n, 2);

function Pipeline() {
  return (
    <motion.ol variants={list} initial="hidden" animate="shown" className="flex flex-wrap items-center gap-2" aria-label="Les étapes du calcul">
      {copy.methode.pipeline.map((step, i) => (
        <motion.li key={step} variants={item} className="flex items-center gap-2">
          <span className="rounded-full bg-accent-soft px-3 py-1 text-label font-medium text-accent">{step}</span>
          {i < copy.methode.pipeline.length - 1 && <span aria-hidden className="text-muted">→</span>}
        </motion.li>
      ))}
    </motion.ol>
  );
}

/** 21 indicators -> 4 sector scores -> 1 global score, with the most fragile commune as the worked example. */
function Pyramid() {
  const { communes } = useCore();
  const ex = communes.find((c) => c.rank === 1) ?? communes[0];
  const p = copy.methode.pyramid;
  const n = (a: Axis) => ex.breakdown?.[a].length ?? 0;
  const tier = "rounded-xl px-4 py-3 text-center";
  return (
    <figure className="flex flex-col items-center gap-2" aria-label={p.label} data-testid="pyramid">
      <figcaption className="self-start text-label font-medium">{p.label}</figcaption>
      <div className={`${tier} w-[44%] min-w-[220px] text-white`} style={{ background: "var(--vuln-5)" }}>
        <p className="text-label font-medium">{p.level3} : <span className="num">{fmtDec(ex.ivnc, 1)}</span></p>
        <p className="text-caption opacity-90">{p.level3Text}</p>
      </div>
      <span aria-hidden className="text-muted">▲</span>
      <div className={`${tier} w-[72%] min-w-[280px]`} style={{ background: "var(--vuln-3)" }}>
        <p className="text-label font-medium">{p.level2}</p>
        <div className="mt-2 grid grid-cols-4 gap-2">
          {AXES.map((a) => (
            <div key={a} className="rounded-lg bg-surface/80 px-1 py-1.5">
              <p className="truncate text-caption">{copy.axes[a]}</p>
              <p className="num text-label font-medium">{fmtDec(ex.axes[a] * 100, 0)}</p>
            </div>
          ))}
        </div>
        <p className="mt-2 text-caption">{p.level2Text}</p>
      </div>
      <span aria-hidden className="text-muted">▲</span>
      <div className={`${tier} w-full`} style={{ background: "var(--vuln-1)" }}>
        <p className="text-label font-medium">{p.level1}</p>
        {ex.breakdown && (
          <div className="mt-2 grid grid-cols-4 gap-2">
            {AXES.map((a) => <p key={a} className="text-caption text-muted">{p.count(n(a))}</p>)}
          </div>
        )}
        <p className="mt-1 text-caption">{p.level1Text}</p>
      </div>
      <p className="self-start text-caption text-muted">
        {p.example(ex.name)} : ({AXES.map((a) => fmtDec(ex.axes[a] * 100, 0)).join(" + ")}) / 4 = {fmtDec(ex.ivnc, 1)}
      </p>
    </figure>
  );
}

function ValidationBlock() {
  const v = useLoad(loadValidation);
  const points = useMemo(() => (v?.points ?? [])
    .filter((p) => p.poverty_2024 != null)
    .map((p) => ({ x: p.ivnc, y: p.poverty_2024 as number, name: p.name, rural: p.is_rural })), [v]);
  if (!v) return <Skeleton style={{ height: 300 }} />;
  const pov = v.correlations.find((c) => c.target === "poverty_2024_pct" && c.group === "all");
  const ict = v.correlations.find((c) => c.target === "comm_deprived_2024_pct" && c.group === "all");
  return (
    <div className="flex flex-col gap-3">
      {pov ? <p className="text-body font-medium">{copy.methode.validationLead(dec2(pov.spearman))}</p>
           : <p className="text-label text-muted">{copy.methode.validationPending}</p>}
      {ict && <p className="text-label">{copy.methode.validationIndep(dec2(ict.spearman), dec2(ict.ci_low), dec2(ict.ci_high))}</p>}
      {v.provincial_spearman != null && <p className="text-label">{copy.methode.validationProv(dec2(v.provincial_spearman))}</p>}
      <Scatter points={points} xLabel={copy.methode.scatterX} yLabel={copy.methode.scatterY} />
      <p className="text-caption text-muted">{copy.methode.scatterLegend}</p>
    </div>
  );
}

export default function Methode() {
  const { kpis } = useCore();
  const view = useMemo<MapView>(() => ({ mode: "ivnc", camera: "keep", covered: true }), []);
  useMapView(view);
  return (
    <>
      <FilterBar title={copy.methode.title} />
      <div className="pointer-events-auto min-h-0 flex-1 overflow-y-auto bg-bg">
        <div className="mx-auto flex max-w-3xl flex-col gap-6 px-6 py-10">
          <p className="text-h2 font-light text-muted">{copy.methode.lead}</p>
          <p className="-mt-3 text-label text-muted">{copy.brand.meaning}</p>
          <div className="card !py-2">
            <AccordionItem title={copy.methode.sources} defaultOpen>
              <div className="flex flex-col gap-4">
                <Pipeline />
                <ul className="flex flex-col gap-2">
                  {copy.methode.sourcesList.map(([s, d]) => (
                    <li key={s} className="text-label"><span className="font-medium">{s}</span> : {d}</li>
                  ))}
                </ul>
              </div>
            </AccordionItem>
            <AccordionItem title={copy.methode.costSources}>
              <CostSources />
            </AccordionItem>
            <AccordionItem title={copy.methode.index}>
              <div className="flex flex-col gap-4">
                <Pyramid />
                <ul className="flex flex-col gap-2 text-label">{copy.methode.indexText.map((t) => <li key={t}>{t}</li>)}</ul>
              </div>
            </AccordionItem>
            <AccordionItem title={copy.methode.validation}>
              <ValidationBlock />
            </AccordionItem>
            <AccordionItem title={copy.methode.limits}>
              <ul className="flex list-disc flex-col gap-2 pl-5 text-label">{copy.methode.limitsText.map((t) => <li key={t}>{t}</li>)}</ul>
            </AccordionItem>
            <AccordionItem title={copy.methode.downloads}>
              <ul className="flex flex-col gap-2 text-label">
                {copy.methode.downloadsList.map(([label, href]) => (
                  <li key={href}><a className="learn-more" href={`/${href}`} download>{label}</a></li>
                ))}
              </ul>
            </AccordionItem>
            <AccordionItem title={copy.methode.notebooks}>
              <p className="mb-2 text-label text-muted">{copy.methode.notebooksText}</p>
              <ul className="flex flex-col gap-2 text-label">
                {copy.methode.notebooksList.map(([label, href]) => (
                  <li key={href}><a className="learn-more" href={`/${href}`} target="_blank" rel="noreferrer">{label}</a></li>
                ))}
              </ul>
            </AccordionItem>
          </div>
          <p className="text-caption text-muted">
            {copy.methode.stamp(new Date(kpis.generated_at).toLocaleDateString("fr-FR"), kpis.source_commit)}{" "}
            {kpis.source_line}. {copy.site.credit}.
          </p>
        </div>
      </div>
    </>
  );
}

function CostSources() {
  const costs = useLoad(loadCosts);
  if (!costs) return <Skeleton style={{ height: 96 }} />;
  return (
    <div className="flex flex-col gap-3">
      <p className="text-label text-muted">{copy.methode.costSourcesLead}</p>
      <ul className="flex flex-col gap-2">
        {costs.sources.map((s) => (
          <li key={s.url} className="text-label">
            <a href={s.url} target="_blank" rel="noreferrer" className="learn-more font-medium">{s.project}</a>
            {" "}({s.place}, {s.year}) : <span className="num">{fmtMad(s.cost_mad)}</span>, {s.covers}
          </li>
        ))}
      </ul>
    </div>
  );
}

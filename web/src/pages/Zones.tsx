// 6.4 Zones prioritaires: « Où la vulnérabilité se concentre » (/zones).
// Only the 3 plain classes; HH/LL and p-values stay on the Méthode page.
import { motion } from "motion/react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { Drawer, HowButton } from "../components/Drawer";
import { FilterBar } from "../components/FilterBar";
import { Legend } from "../components/MapLegend";
import { AnimatedNumber } from "../components/AnimatedNumber";
import { fmtInt } from "../data/format";
import { useMapView, type MapView } from "../map/MapProvider";
import { C } from "../map/style";
import { item, list } from "../motion/variants";

export default function Zones() {
  const { communes, byCode } = useCore();
  const navigate = useNavigate();
  const [how, setHow] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const block = useMemo(() => communes.filter((c) => c.zone === "vulnerable"), [communes]);
  const pop = block.reduce((s, c) => s + c.pop, 0);
  const nLow = communes.filter((c) => c.zone === "favorisee").length;

  const view = useMemo<MapView>(() => ({
    mode: "zone",
    camera: "region",
    padding: { top: 90, bottom: 40, left: 440, right: 360 },
    only: hover ? new Set([hover]) : null,
    onSelect: (code) => navigate(`/commune/${code}`),
    tooltip: (code) => {
      const c = byCode.get(code);
      return c ? { title: c.name, lines: [copy.zoneLabels[c.zone]] } : null;
    },
  }), [hover, navigate, byCode]);
  useMapView(view);

  return (
    <>
      <FilterBar title={copy.zones.title} exportName="zones.csv"
                 exportRows={() => communes.map((c) => ({ code: c.code, commune: c.name, province: c.province, zone: copy.zoneLabels[c.zone] }))} />
      <div className="pointer-events-none relative flex min-h-0 flex-1 justify-between gap-4 p-4">
        <motion.div variants={list} initial="hidden" animate="shown" className="flex w-[400px] shrink-0 flex-col gap-4">
          <motion.section variants={item} className="card pointer-events-auto">
            <AnimatedNumber value={block.length} mode="pop" className="text-display font-light" />
            <p className="mt-1 text-body">{copy.zones.takeaway(block.length, fmtInt(pop))}</p>
            <p className="mt-3 text-label text-muted">{copy.zones.lead}</p>
            <div className="mt-3"><HowButton onClick={() => setHow(true)} /></div>
          </motion.section>
          <motion.div variants={item}>
            <Legend title={copy.nav.zones} items={[
              { color: C.zoneHigh, label: `${copy.zoneLabels.vulnerable} (${block.length})` },
              { color: C.zoneLow, label: `${copy.zoneLabels.favorisee} (${nLow})` },
              { color: C.zoneNone, label: copy.zoneLabels.aucune },
            ]} />
          </motion.div>
        </motion.div>
        <motion.section variants={item} initial="hidden" animate="shown"
                        className="card pointer-events-auto w-[320px] shrink-0 self-start">
          <h2 className="mb-2 text-label font-medium">{copy.zones.list}</h2>
          <ul className="flex flex-col" onMouseLeave={() => setHover(null)}>
            {block.map((c) => (
              <li key={c.code}>
                <button type="button" onMouseEnter={() => setHover(c.code)} onFocus={() => setHover(c.code)}
                        onClick={() => navigate(`/commune/${c.code}`)}
                        className="flex w-full justify-between rounded-lg px-2 py-1.5 text-left text-label hover:bg-bg">
                  <span className="font-medium">{c.name}</span><span className="text-muted">{c.province}</span>
                </button>
              </li>
            ))}
          </ul>
        </motion.section>
      </div>
      <Drawer open={how} onClose={() => setHow(false)}>
        {copy.zones.how.map((l) => <p key={l}>{l}</p>)}
      </Drawer>
    </>
  );
}

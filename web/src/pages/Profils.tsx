// 6.3 Profils: « Les 4 types de communes » (/profils).
import { LayoutGroup, motion } from "motion/react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { FilterBar } from "../components/FilterBar";
import { Legend } from "../components/MapLegend";
import { TypeCard } from "../components/TypeCard";
import { useMapView, type MapView } from "../map/MapProvider";
import { TYPE_COLORS } from "../map/style";
import { item, list } from "../motion/variants";

export default function Profils() {
  const { types, communes, byCode } = useCore();
  const navigate = useNavigate();
  const [hover, setHover] = useState<number | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const focus = hover ?? open;

  const view = useMemo<MapView>(() => ({
    mode: "type",
    camera: "region",
    padding: { top: 400, bottom: 30, left: 40, right: 40 },
    focusType: focus,
    onSelect: (code) => navigate(`/commune/${code}`),
    tooltip: (code) => {
      const c = byCode.get(code);
      return c ? { title: c.name, lines: [c.type_label + (c.transitional ? ` (${copy.card.transitional})` : "")] } : null;
    },
  }), [focus, navigate, byCode]);
  useMapView(view);

  return (
    <>
      <FilterBar title={copy.profils.title} />
      <div className="pointer-events-none relative min-h-0 flex-1 p-4 max-md:pointer-events-auto max-md:mt-[38vh] max-md:flex-col max-md:overflow-y-auto max-md:bg-bg max-md:pb-6">
        <LayoutGroup>
          <motion.div variants={list} initial="hidden" animate="shown" className="grid grid-cols-1 items-start gap-4 md:grid-cols-2 xl:grid-cols-4">
            {types.map((t) => (
              <motion.div key={t.type} variants={item}>
                <TypeCard type={t} open={open === t.type} onHover={setHover}
                          onToggle={() => setOpen(open === t.type ? null : t.type)}
                          examples={communes.filter((c) => c.type === t.type && !c.transitional).slice(0, 3)} />
              </motion.div>
            ))}
          </motion.div>
        </LayoutGroup>
        <div className="absolute bottom-6 left-6 flex flex-col items-start gap-2 max-md:static max-md:mt-4">
          <Legend title={copy.nav.profils} items={types.map((t) => ({ color: TYPE_COLORS[t.type - 1], label: t.label }))} />
        </div>
      </div>
    </>
  );
}

// 6.3 Profils: « 4 visages de la fracture » (/profils).
import { LayoutGroup, motion } from "motion/react";
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useCore } from "../App";
import { copy } from "../copy.fr";
import { Drawer, HowButton } from "../components/Drawer";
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
  const [how, setHow] = useState(false);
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
      <FilterBar title={copy.profils.title} exportName="profils.csv"
                 exportRows={() => communes.map((c) => ({ code: c.code, commune: c.name, province: c.province, profil: c.type_label, entre_deux: c.transitional ? "oui" : "non" }))} />
      <div className="pointer-events-none relative min-h-0 flex-1 p-4">
        <p className="mb-3 text-label text-muted">{copy.profils.lead}</p>
        <LayoutGroup>
          <motion.div variants={list} initial="hidden" animate="shown" className="grid grid-cols-4 items-start gap-4">
            {types.map((t) => (
              <motion.div key={t.type} variants={item}>
                <TypeCard type={t} open={open === t.type} onHover={setHover}
                          onToggle={() => setOpen(open === t.type ? null : t.type)}
                          examples={communes.filter((c) => c.type === t.type && !c.transitional).slice(0, 3)} />
              </motion.div>
            ))}
          </motion.div>
        </LayoutGroup>
        <div className="absolute bottom-6 left-6 flex flex-col items-start gap-2">
          <Legend title={copy.nav.profils} items={types.map((t) => ({ color: TYPE_COLORS[t.type - 1], label: t.label }))} />
          <p className="pointer-events-auto rounded-xl bg-surface/95 px-3 py-2 text-caption text-muted shadow-card">
            {copy.profils.footnote} <HowButton onClick={() => setHow(true)} />
          </p>
        </div>
      </div>
      <Drawer open={how} onClose={() => setHow(false)}>
        {copy.profils.how.map((l) => <p key={l}>{l}</p>)}
      </Drawer>
    </>
  );
}

// MapLegend (DESIGN §4): swatches with text, so colour is never the only signal.
import { copy } from "../copy.fr";
import type { Kpis } from "../data/types";
import { fmtDec } from "../data/format";

export function IvncLegend({ kpis }: { kpis: Kpis }) {
  return (
    <Legend title={copy.accueil.legend} items={kpis.ivnc_classes.map((c, i) => ({
      color: c.color, label: `${copy.levels[i]} (${fmtDec(c.min, 0)}–${fmtDec(c.max, 0)})`,
    }))} />
  );
}

export function Legend({ title, items }: { title: string; items: { color: string; label: string; round?: boolean }[] }) {
  return (
    <div className="pointer-events-auto rounded-xl bg-surface/95 px-3 py-2.5 shadow-card">
      <p className="mb-1.5 text-caption font-medium">{title}</p>
      <ul className="flex flex-col gap-1">
        {items.map((it) => (
          <li key={it.label} className="flex items-center gap-2 text-caption text-muted">
            <span className={`inline-block h-3 w-3 ${it.round ? "rounded-full" : "rounded-[3px]"} border border-black/10`}
                  style={{ background: it.color }} />
            {it.label}
          </li>
        ))}
      </ul>
    </div>
  );
}

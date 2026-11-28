// CommuneCard (DESIGN §4): name, province, IVNC /100 in a ring, 3 badges,
// recommended action, « Voir la fiche → ». Opens with « Panel reveal ».
import { motion } from "motion/react";
import { useEffect } from "react";
import { Link } from "react-router";
import { copy } from "../copy.fr";
import { fmtInt, top20Sentence } from "../data/format";
import type { Commune, TypeProfile } from "../data/types";
import { panel } from "../motion/variants";
import { Badge, Chevron, LevelBadge, ZoneBadge } from "./ui";

export function ScoreRing({ value, size = 76 }: { value: number; size?: number }) {
  const r = size / 2 - 6;
  const len = 2 * Math.PI * r;
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} aria-hidden className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line)" strokeWidth="6" />
        <motion.circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--vuln-4)" strokeWidth="6"
          strokeLinecap="round" strokeDasharray={len}
          initial={{ strokeDashoffset: len }} animate={{ strokeDashoffset: len * (1 - value / 100) }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="num text-h2 font-medium">{Math.round(value)}</span>
        <span className="text-caption text-muted">{copy.card.outOf}</span>
      </div>
    </div>
  );
}

export function CommuneCard({ commune, type, onClose, large = false, showLink = true }: {
  commune: Commune; type?: TypeProfile; onClose?: () => void; large?: boolean; showLink?: boolean;
}) {
  useEffect(() => {
    if (!onClose) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const unc = top20Sentence(commune.top20_probability);
  return (
    <motion.article
      key={commune.code}
      variants={panel} initial="hidden" animate="shown" exit="gone"
      className={`card pointer-events-auto relative ${large ? "" : "w-[340px] max-md:w-full"}`}
      aria-label={`${commune.name}, IVNC ${Math.round(commune.ivnc)} sur 100`}
    >
      {onClose && (
        <button type="button" onClick={onClose} aria-label={copy.site.close}
                className="absolute right-3 top-3 rounded-full px-2 text-h2 leading-none text-muted hover:text-ink">×</button>
      )}
      <div className="flex items-center gap-4">
        <ScoreRing value={commune.ivnc} size={large ? 96 : 76} />
        <div className="min-w-0">
          <h2 className={`${large ? "text-[28px] leading-[34px]" : "text-h2"} font-medium`}>{commune.name}</h2>
          <p className="text-label text-muted">{commune.province} · <span className="num">{fmtInt(commune.pop)}</span> hab.</p>
          <p className="text-caption text-muted">{copy.card.rank(commune.rank)}</p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <LevelBadge ivncClass={commune.ivnc_class} />
        <Badge tone="accent">{commune.type_label}{commune.transitional ? ` (${copy.card.transitional})` : ""}</Badge>
        <ZoneBadge zone={commune.zone} />
        <Badge>{copy.card.weakest} : {copy.axes[commune.weakest_axis]}</Badge>
      </div>
      {unc && <p className="mt-3 text-label text-muted">{unc}.</p>}
      {type && (
        <p className="mt-3 text-label">
          <span className="font-medium">{copy.card.action} : </span>{type.policy}.
        </p>
      )}
      {showLink && (
        <Link to={`/commune/${commune.code}`} className="learn-more mt-4 text-label">
          {copy.card.seeSheet} <Chevron />
        </Link>
      )}
    </motion.article>
  );
}

// RankList + Badge (DESIGN §4): the most vulnerable communes; row hover highlights the map.
import { motion } from "motion/react";
import { copy } from "../copy.fr";
import type { Commune } from "../data/types";
import { item, list } from "../motion/variants";
import { LevelBadge } from "./ui";

export function RankList({ communes, onHover, onOpen, selected, value, level }: {
  communes: Commune[]; onHover?: (code: string | null) => void; onOpen: (code: string) => void;
  selected?: string | null;
  value?: (c: Commune) => number;   // score shown on the right (default: the global score)
  level?: (c: Commune) => number;   // class 1..5 of the badge (default: the global class)
}) {
  return (
    <motion.ol variants={list} initial="hidden" animate="shown" className="flex flex-col"
               onMouseLeave={() => onHover?.(null)}>
      {communes.map((c, i) => (
        <motion.li key={c.code} variants={item}>
          <button
            type="button"
            onMouseEnter={() => onHover?.(c.code)}
            onFocus={() => onHover?.(c.code)}
            onClick={() => onOpen(c.code)}
            className={`grid w-full grid-cols-[20px_1fr_auto_32px] items-center gap-3 rounded-lg px-2 py-[3px] text-left hover:bg-bg ${selected === c.code ? "bg-accent-soft" : ""}`}
          >
            <span className="num text-label text-muted">{i + 1}</span>
            <span className="min-w-0 truncate text-label">
              <span className="font-medium">{c.name}</span>
              <span className="text-caption text-muted"> · {c.province}</span>
            </span>
            <LevelBadge ivncClass={level ? level(c) : c.ivnc_class} />
            <span className="num text-right text-label">{Math.round(value ? value(c) : c.ivnc)}</span>
          </button>
        </motion.li>
      ))}
      {!communes.length && <li className="py-4 text-label text-muted">{copy.commune.noResult}</li>}
    </motion.ol>
  );
}

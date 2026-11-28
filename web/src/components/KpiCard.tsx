// KpiCard (DESIGN §4): label, big Mono number, one-line context. The number
// counts up on first mount only (« Number pop-in »).
import { motion } from "motion/react";
import { item } from "../motion/variants";
import { AnimatedNumber } from "./AnimatedNumber";

export function KpiCard({ value, label, context, format, delay = 0, mode = "pop" }: {
  value: number; label: string; context?: string; format?: (n: number) => string;
  delay?: number; mode?: "pop" | "spin";
}) {
  return (
    <motion.div variants={item} className="flex min-w-0 flex-col">
      <AnimatedNumber value={value} mode={mode} format={format} delay={delay}
                      className="text-[34px] leading-[38px] font-light tracking-tight" />
      <span className="mt-0.5 text-label font-medium leading-5">{label}</span>
      {context && <span className="text-caption text-muted">{context}</span>}
    </motion.div>
  );
}

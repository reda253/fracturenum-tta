// 72-px icon sidebar (DESIGN §3 Layout). Active page: teal icon on --accent-soft
// with a 3-px bar; « Icon swap » (scale + fade) when the page changes.
// Under 768 px it becomes a bottom tab bar.
import { AnimatePresence, motion } from "motion/react";
import { NavLink } from "react-router";
import { copy } from "../copy.fr";
import { TiziMark } from "./TiziLogo";

const ICONS: Record<string, string> = {
  accueil: "M3 12l9-8 9 8M5 10v10h5v-6h4v6h5V10",
  commune: "M12 21s7-6.2 7-12a7 7 0 10-14 0c0 5.8 7 12 7 12zm0-9a3 3 0 100-6 3 3 0 000 6z",
  profils: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  zones: "M12 3a9 9 0 100 18 9 9 0 000-18zm0 5a4 4 0 100 8 4 4 0 000-8z",
  simulateur: "M4 18h16M7 15v-4M12 15V6M17 15v-7",
  methode: "M6 3h9l4 4v14H6zM14 3v5h5M9 13h7M9 17h7",
};
export const NAV = [
  { key: "accueil", to: "/" },
  { key: "commune", to: "/commune" },
  { key: "profils", to: "/profils" },
  { key: "zones", to: "/zones" },
  { key: "simulateur", to: "/simulateur" },
  { key: "methode", to: "/methode" },
] as const;

function Icon({ d, active }: { d: string; active: boolean }) {
  return (
    <AnimatePresence mode="popLayout" initial={false}>
      <motion.svg
        key={active ? "on" : "off"}
        width="22" height="22" viewBox="0 0 24 24" aria-hidden
        initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.6, opacity: 0 }}
        transition={{ duration: 0.15 }}
      >
        <path d={d} fill="none" stroke="currentColor" strokeWidth={active ? 2 : 1.6}
              strokeLinecap="round" strokeLinejoin="round" />
      </motion.svg>
    </AnimatePresence>
  );
}

export function Sidebar() {
  return (
    <nav aria-label="Pages"
         className="fixed inset-x-0 bottom-0 z-40 flex h-16 justify-around border-t border-line bg-surface md:static md:h-full md:w-[72px] md:flex-col md:justify-start md:gap-2 md:border-r md:border-t-0 md:pt-4">
      <NavLink to="/" aria-label={`${copy.brand.name}, accueil`}
               className="hidden md:mb-3 md:flex md:flex-col md:items-center md:gap-1">
        <TiziMark size={36} />
        <span className="text-[13px] font-medium leading-none tracking-tight text-ink">{copy.brand.name}</span>
      </NavLink>
      {NAV.map(({ key, to }) => {
        const label = copy.nav[key];
        return (
          <NavLink key={key} to={to} end={to === "/"} aria-label={label} title={label}
                   className="group relative flex items-center justify-center md:h-12">
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute left-0 top-2 bottom-2 hidden w-[3px] rounded-r bg-accent md:block" />}
                <span className={`flex h-11 w-11 items-center justify-center rounded-xl transition-colors ${isActive ? "bg-accent-soft text-accent" : "text-muted group-hover:text-ink"}`}>
                  <Icon d={ICONS[key]} active={isActive} />
                </span>
                <span role="tooltip" className="pointer-events-none absolute left-[64px] z-50 hidden whitespace-nowrap rounded-lg bg-ink px-2.5 py-1 text-caption text-white opacity-0 transition-opacity delay-75 group-hover:opacity-100 md:block">
                  {label}
                </span>
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );
}

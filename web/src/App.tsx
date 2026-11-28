// Shell: sidebar + persistent map + routed pages with AnimatePresence (DESIGN §7.2).
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { createContext, lazy, Suspense, useContext, useRef } from "react";
import { BrowserRouter, Route, Routes, useLocation } from "react-router";
import { copy } from "./copy.fr";
import { Sidebar } from "./components/Sidebar";
import { ToastProvider } from "./components/Toast";
import { ErrorBoundary, Skeleton } from "./components/ui";
import { loadCore, useLoad } from "./data/load";
import type { CoreData } from "./data/types";
import { MapProvider } from "./map/MapProvider";
import { page, pageSlide, reduced } from "./motion/variants";
import Accueil from "./pages/Accueil";

// Pages with charts load on demand, so the home page never downloads ECharts.
const MaCommune = lazy(() => import("./pages/MaCommune"));
const Methode = lazy(() => import("./pages/Methode"));
const Profils = lazy(() => import("./pages/Profils"));
const Simulateur = lazy(() => import("./pages/Simulateur"));
const Zones = lazy(() => import("./pages/Zones"));

const CoreCtx = createContext<CoreData | null>(null);
export const useCore = () => {
  const c = useContext(CoreCtx);
  if (!c) throw new Error("useCore outside the shell");
  return c;
};

function pageKey(path: string) {
  return path.startsWith("/commune") ? "/commune" : path;
}

function AnimatedRoutes() {
  const location = useLocation();
  const reduce = useReducedMotion();
  const key = pageKey(location.pathname);
  const prev = useRef(key);
  // Page slide only between the list/map pages and the commune profile.
  const dir = key === "/commune" ? 1 : prev.current === "/commune" ? -1 : 0;
  if (prev.current !== key) prev.current = key;
  const variants = reduce ? reduced : dir !== 0 ? pageSlide : page;
  return (
    <AnimatePresence mode="wait" custom={dir} initial={false}>
      <motion.div
        key={key}
        custom={dir}
        variants={variants}
        initial="initial"
        animate="enter"
        exit="exit"
        className="pointer-events-none absolute inset-0 z-10 flex flex-col"
      >
        <Suspense fallback={<div className="h-16 border-b border-line bg-surface" />}>
        <Routes location={location}>
          <Route path="/" element={<Accueil />} />
          <Route path="/commune" element={<MaCommune />} />
          <Route path="/commune/:code" element={<MaCommune />} />
          <Route path="/profils" element={<Profils />} />
          <Route path="/zones" element={<Zones />} />
          <Route path="/simulateur" element={<Simulateur />} />
          <Route path="/methode" element={<Methode />} />
          <Route path="*" element={<Accueil />} />
        </Routes>
        </Suspense>
      </motion.div>
    </AnimatePresence>
  );
}

function Loading() {
  return (
    <div className="flex h-full flex-col" aria-busy="true" aria-label={copy.site.loading}>
      <div className="h-16 border-b border-line bg-surface" />
      <div className="relative flex-1">
        <Skeleton className="absolute inset-6 rounded-[16px]" />
        <div className="absolute bottom-10 left-10 flex gap-4">
          <Skeleton style={{ width: 420, height: 240 }} className="rounded-[16px] bg-white" />
          <Skeleton style={{ width: 360, height: 240 }} className="rounded-[16px] bg-white" />
        </div>
      </div>
    </div>
  );
}

function Shell() {
  const core = useLoad(loadCore);
  return (
    <div className="flex h-full flex-col-reverse md:flex-row">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:p-2">{copy.site.skip}</a>
      <Sidebar />
      <main id="main" className="relative min-h-0 flex-1 overflow-hidden pb-16 md:pb-0">
        {!core ? <Loading /> : (
          <CoreCtx.Provider value={core}>
            <MapProvider core={core}>
              <AnimatedRoutes />
            </MapProvider>
          </CoreCtx.Provider>
        )}
      </main>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <ErrorBoundary>
          <Shell />
        </ErrorBoundary>
      </ToastProvider>
    </BrowserRouter>
  );
}

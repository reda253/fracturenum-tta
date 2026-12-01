// The persistent map (DESIGN §7.2): mounted once by the shell, never unmounted.
// Pages describe what they want with useMapView(); the provider applies it.
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as MLMap, MapLayerMouseEvent } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
// The worker is resolved relative to the library file, which Vite moves; point at it explicitly.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode,
} from "react";
import { useReducedMotion } from "motion/react";
import type { CoreData, DemandGeo, SitesGeo } from "../data/types";
import { C, CITIES, baseStyle, bboxOf, fitBox, fillColor, fillOpacity, type MapMode } from "./style";
import { MapTooltip, type TooltipState } from "./MapTooltip";
import { copy } from "../copy.fr";
import { AXES, quintileClasses } from "../data/scores";
import type { Axis } from "../data/types";

export type Camera = "region" | "rif" | "coast" | "keep";
export interface Padding { top: number; bottom: number; left: number; right: number }
export interface MapView {
  mode: MapMode;
  score?: Axis | null;              // "ivnc" mode only: colour by one axis instead of the global score
  camera?: Camera;
  padding?: Partial<Padding>;
  province?: string | null;         // dims the other provinces
  focusType?: number | null;        // dims the other types (Profils hover)
  only?: Set<string> | null;        // dims every commune not in the set
  selected?: string | null;         // 3-px outline + camera eases to it
  highlight?: string | null;        // 2-px outline only (list hover), no camera move
  covered?: boolean;                // a full page hides the map: no 2D button, no source line
  sim?: { siteIds: string[]; reached: Set<number>; sites: SitesGeo; demand: DemandGeo } | null;
  onSelect?: (code: string) => void;
  tooltip?: (code: string) => { title: string; lines: string[] } | null;
}

interface Ctx {
  map: MLMap | null;
  ready: boolean;
  setView: (v: MapView) => void;
  threeD: boolean;
  setHiddenAll: (hidden: boolean) => void;
  reveal: (codes: string[], gapMs: number) => Promise<void>;
  fly: (camera: Camera, opts?: { duration?: number; pitch?: number }) => void;
}
maplibregl.setWorkerUrl(workerUrl);

const MapCtx = createContext<Ctx | null>(null);
export const useMapCtx = () => {
  const c = useContext(MapCtx);
  if (!c) throw new Error("useMapCtx outside MapProvider");
  return c;
};

/** Pages call this with a memoised view; it is applied whenever it changes. */
export function useMapView(view: MapView): void {
  const { setView } = useMapCtx();
  useEffect(() => setView(view), [view, setView]);
}

const DEFAULT_PAD: Padding = { top: 96, bottom: 48, left: 48, right: 48 };
const RIF_CENTER: [number, number] = [-4.75, 35.02];
const COAST_CENTER: [number, number] = [-5.8, 35.75];

export function MapProvider({ core, children }: { core: CoreData; children: ReactNode }) {
  const holder = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MLMap | null>(null);
  const [ready, setReady] = useState(false);
  const [view, setView] = useState<MapView>({ mode: "ivnc", camera: "region" });
  const [threeD, setThreeD] = useState(() => localStorage.getItem("map2d") !== "1");
  const [tooltip, setTooltip] = useState<TooltipState | null>(null);
  const reduce = useReducedMotion() ?? false;
  const viewRef = useRef(view);
  viewRef.current = view;
  const hoverRef = useRef<string | null>(null);
  const demandStates = useRef<Set<number>>(new Set());
  const offlineRef = useRef(false);
  const [offline, setOffline] = useState(false);

  // --- create once ---------------------------------------------------------
  useEffect(() => {
    if (!holder.current || mapRef.current) return;
    const [w, s, e, n] = core.kpis.bbox;
    const map = new maplibregl.Map({
      container: holder.current,
      style: baseStyle(),
      bounds: [[w, s], [e, n]],
      fitBoundsOptions: { padding: 40 },
      pitch: threeD ? 45 : 0,
      bearing: threeD ? -15 : 0,
      maxPitch: 60,
      attributionControl: { compact: true },
      dragRotate: true,
      fadeDuration: 0,
    });
    mapRef.current = map;
    if (import.meta.env.DEV) (window as unknown as { __map: MLMap }).__map = map;
    map.keyboard.enable();
    let warned = false;
    // Offline pitch (plan §9): when the terrain tiles cannot load, drop the 3D
    // terrain and the live hillshade, and show the bundled relief image instead.
    const goOffline = () => {
      if (offlineRef.current || !map.getLayer("relief-offline")) return;
      offlineRef.current = true;
      map.setTerrain(null);
      map.setLayoutProperty("hillshade", "visibility", "none");
      map.setLayoutProperty("relief-offline", "visibility", "visible");
      setOffline(true);
    };
    map.on("error", (ev: maplibregl.ErrorEvent & { sourceId?: string }) => {
      if (ev.sourceId === "terrain" || ev.sourceId === "hill") goOffline();
      if (!warned) { console.warn("map:", ev.error?.message); warned = true; }
    });
    map.on("load", () => {
      const geo = structuredClone(core.geo);
      const axisClasses = Object.fromEntries(AXES.map((a) => [a, quintileClasses(core.communes, a).classOf]));
      for (const f of geo.features) {
        const c = core.byCode.get(f.properties.code)!;
        Object.assign(f.properties, {
          ivnc_class: c.ivnc_class, type: c.type, zone: c.zone, province: c.province, name: c.name,
          ...Object.fromEntries(AXES.map((a) => [`class_${a}`, axisClasses[a].get(c.code)])),
        });
      }
      map.addSource("communes", { type: "geojson", data: geo, promoteId: "code" });
      map.addSource("provinces", { type: "geojson", data: core.geo.provinces });
      map.addSource("demand", { type: "geojson", data: { type: "FeatureCollection", features: [] }, promoteId: "i" });
      map.addSource("sites", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "commune-fill", type: "fill", source: "communes",
        paint: { "fill-color": fillColor("ivnc"), "fill-opacity": fillOpacity(0.85),
                 "fill-opacity-transition": { duration: 300 }, "fill-color-transition": { duration: 300 } },
      });
      const [bw, bs, be, bn] = core.kpis.bbox;
      map.addSource("relief", {
        type: "image", url: `${import.meta.env.BASE_URL}hillshade_tta.png`,
        coordinates: [[bw, bn], [be, bn], [be, bs], [bw, bs]],
      });
      map.addLayer({
        id: "relief-offline", type: "raster", source: "relief", layout: { visibility: "none" },
        paint: { "raster-opacity": 0.9, "raster-fade-duration": 0 },
      });
      map.addLayer({
        id: "hillshade", type: "hillshade", source: "hill",
        paint: {
          "hillshade-exaggeration": 0.35, "hillshade-shadow-color": "#3B3A36",
          "hillshade-highlight-color": "#FFFFFF", "hillshade-accent-color": "#5A5750",
          "hillshade-illumination-direction": 315,
        },
      });
      map.addLayer({
        id: "commune-line", type: "line", source: "communes",
        paint: { "line-color": "#FFFFFF", "line-width": 0.6, "line-opacity": 0.8 },
      });
      map.addLayer({
        id: "province-line", type: "line", source: "provinces",
        paint: { "line-color": C.text, "line-width": 0.8, "line-opacity": 0.5 },
      });
      map.addLayer({
        id: "commune-hl", type: "line", source: "communes",
        paint: {
          "line-color": C.accent,
          "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 3,
                         ["boolean", ["feature-state", "hover"], false], 2, 0],
        },
      });
      map.addLayer({
        id: "demand", type: "circle", source: "demand", layout: { visibility: "none" },
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["sqrt", ["get", "pop"]], 0, 1.2, 50, 4, 200, 9],
          "circle-color": ["case", ["boolean", ["feature-state", "reached"], false], C.vuln[3], C.grey],
          "circle-opacity": ["case", ["boolean", ["feature-state", "reached"], false], 0.85, 0.4],
          "circle-color-transition": { duration: 250 }, "circle-opacity-transition": { duration: 250 },
          "circle-pitch-alignment": "map",
        },
      });
      map.addLayer({
        id: "sites", type: "circle", source: "sites", layout: { visibility: "none" },
        paint: { "circle-radius": 5, "circle-color": C.accent, "circle-stroke-color": "#FFFFFF",
                 "circle-stroke-width": 2, "circle-pitch-alignment": "map" },
      });
      for (const [name, lon, lat] of CITIES) {
        const el = document.createElement("div");
        el.className = "city-label";
        el.textContent = name;
        new maplibregl.Marker({ element: el, anchor: "bottom" }).setLngLat([lon, lat]).addTo(map);
      }
      if (!navigator.onLine) goOffline();
      else if (threeD) map.setTerrain({ source: "terrain", exaggeration: 1.5 });
      setReady(true);
    });

    // hover + tooltip (« Tooltip open/close »: delayed in, instant out)
    map.on("mousemove", "commune-fill", (ev: MapLayerMouseEvent) => {
      const code = ev.features?.[0]?.properties?.code as string | undefined;
      if (!code) return;
      if (hoverRef.current && hoverRef.current !== code)
        map.setFeatureState({ source: "communes", id: hoverRef.current }, { hover: false });
      hoverRef.current = code;
      map.setFeatureState({ source: "communes", id: code }, { hover: true });
      map.getCanvas().style.cursor = viewRef.current.onSelect ? "pointer" : "";
      const content = viewRef.current.tooltip?.(code);
      setTooltip(content ? { x: ev.point.x, y: ev.point.y, key: code, ...content } : null);
    });
    map.on("mouseleave", "commune-fill", () => {
      if (hoverRef.current) map.setFeatureState({ source: "communes", id: hoverRef.current }, { hover: false });
      hoverRef.current = null;
      map.getCanvas().style.cursor = "";
      setTooltip(null);
    });
    map.on("click", "commune-fill", (ev: MapLayerMouseEvent) => {
      const code = ev.features?.[0]?.properties?.code as string | undefined;
      if (code) viewRef.current.onSelect?.(code);
    });
    return () => { map.remove(); mapRef.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // --- camera --------------------------------------------------------------
  // On a phone the cards sit under the map, so the page paddings do not apply.
  const padding = useCallback((p?: Partial<Padding>): Padding => (
    window.innerWidth < 768 ? { top: 72, bottom: 12, left: 12, right: 12 } : { ...DEFAULT_PAD, ...p }
  ), []);
  const fly = useCallback((camera: Camera, opts: { duration?: number; pitch?: number } = {}) => {
    const map = mapRef.current;
    if (!map || camera === "keep") return;
    const pad = padding(viewRef.current.padding);
    const pitch = opts.pitch ?? (threeD ? 45 : 0);
    const bearing = threeD ? -15 : 0;
    let target: maplibregl.CameraOptions | undefined;
    if (camera === "region") {
      const [w, s, e, n] = core.kpis.bbox;
      const el = map.getContainer();
      target = fitBox([[w + 0.25, s + 0.15], [e - 0.15, n - 0.2]], el.clientWidth, el.clientHeight, pad, threeD ? 0.25 : 0);
    } else {
      const center = camera === "rif" ? RIF_CENTER : COAST_CENTER;
      target = { center, zoom: camera === "rif" ? 8.4 : 8.8 };
    }
    if (!target) return;
    const opt = { ...target, pitch, bearing, padding: pad };
    if (reduce) map.jumpTo(opt);
    else map.flyTo({ ...opt, duration: opts.duration ?? 900, curve: 1.3, essential: false,
                     easing: (t) => 1 - Math.pow(1 - t, 3) });
  }, [core.kpis.bbox, padding, reduce, threeD]);

  // --- apply the view --------------------------------------------------------
  const prevView = useRef<MapView | null>(null);
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const prev = prevView.current;
    prevView.current = view;
    const sim = view.mode === "sim";
    map.setPaintProperty("commune-fill", "fill-color", fillColor(view.mode, view.score));
    map.setPaintProperty("commune-fill", "fill-opacity", fillOpacity(sim ? 0.55 : 0.85));
    for (const c of core.communes) {
      const dim = (view.province != null && c.province !== view.province)
        || (view.focusType != null && c.type !== view.focusType)
        || (view.only != null && !view.only.has(c.code));
      const st: Record<string, boolean> = { dim, selected: c.code === view.selected };
      if (view.highlight !== undefined || prev?.highlight) st.hover = c.code === view.highlight;
      map.setFeatureState({ source: "communes", id: c.code }, st);
    }
    // simulator layers
    map.setLayoutProperty("demand", "visibility", sim ? "visible" : "none");
    map.setLayoutProperty("sites", "visibility", sim ? "visible" : "none");
    if (sim && view.sim) {
      if (prev?.sim?.demand !== view.sim.demand)
        (map.getSource("demand") as GeoJSONSource).setData(view.sim.demand);
      if (prev?.sim?.sites !== view.sim.sites)
        (map.getSource("sites") as GeoJSONSource).setData(view.sim.sites);
      map.setFilter("sites", ["in", ["get", "site_id"], ["literal", view.sim.siteIds]]);
      const next = view.sim.reached;
      for (const i of demandStates.current) if (!next.has(i)) map.setFeatureState({ source: "demand", id: i }, { reached: false });
      for (const i of next) if (!demandStates.current.has(i)) map.setFeatureState({ source: "demand", id: i }, { reached: true });
      demandStates.current = new Set(next);
    }
    // camera: only when the page or the selection changes, never on a filter change
    if (view.selected && view.selected !== prev?.selected) {
      const f = core.geo.features.find((x) => x.properties.code === view.selected);
      if (f) {
        const pad = padding(view.padding);
        const el = map.getContainer();
        const cam = fitBox(bboxOf(f.geometry), el.clientWidth, el.clientHeight, pad);
        cam.zoom = Math.min(cam.zoom - 0.7, 10);
        {
          const opt = { ...cam, pitch: threeD ? 50 : 0, bearing: threeD ? -15 : 0, padding: pad };
          if (reduce) map.jumpTo(opt); else map.easeTo({ ...opt, duration: 700 });
        }
      }
    } else if (view.camera && view.camera !== "keep" && (prev?.camera !== view.camera || prev?.mode !== view.mode)) {
      fly(view.camera);
    }
  }, [view, ready, core, fly, padding, reduce, threeD]);

  // --- 2D / 3D toggle --------------------------------------------------------
  const toggle3d = () => {
    const map = mapRef.current;
    const next = !threeD;
    setThreeD(next);
    localStorage.setItem("map2d", next ? "0" : "1");
    if (!map) return;
    if (!offlineRef.current) map.setTerrain(next ? { source: "terrain", exaggeration: 1.5 } : null);
    const opt = { pitch: next ? 45 : 0, bearing: next ? -15 : 0 };
    if (reduce) map.jumpTo(opt); else map.easeTo({ ...opt, duration: 500 });
  };

  // --- intro helpers ---------------------------------------------------------
  const setHiddenAll = useCallback((hidden: boolean) => {
    const map = mapRef.current;
    if (!map) return;
    for (const c of core.communes) map.setFeatureState({ source: "communes", id: c.code }, { hidden });
  }, [core.communes]);
  const reveal = useCallback((codes: string[], gapMs: number) => new Promise<void>((resolve) => {
    const map = mapRef.current;
    if (!map) return resolve();
    let i = 0;
    const step = () => {
      const batch = Math.max(1, Math.round(16 / gapMs));
      for (let k = 0; k < batch && i < codes.length; k++, i++)
        map.setFeatureState({ source: "communes", id: codes[i] }, { hidden: false });
      if (i < codes.length) setTimeout(step, gapMs * batch); else resolve();
    };
    step();
  }), []);

  const value = useMemo<Ctx>(() => ({
    map: mapRef.current, ready, setView, threeD, setHiddenAll, reveal, fly,
  }), [ready, threeD, setHiddenAll, reveal, fly]);

  return (
    <MapCtx.Provider value={value}>
      <div className="absolute inset-0 max-md:bottom-auto max-md:h-[calc(38vh+64px)]" role="region" aria-label="Carte des 146 communes">
        <div ref={holder} className="h-full w-full" />
      </div>
      <MapTooltip state={tooltip} />
      {!view.covered && (
        <>
          <button
            type="button"
            onClick={toggle3d}
            className="absolute bottom-10 right-4 z-20 rounded-full bg-surface px-4 py-2 text-label font-medium shadow-card hover:bg-accent-soft"
            aria-pressed={!threeD}
            title={threeD ? copy.site.map2dTitle : copy.site.map3dTitle}
          >
            {threeD ? copy.site.map2d : copy.site.map3d}
          </button>
          {offline && (
            <span className="absolute bottom-11 right-20 z-20 rounded-full bg-surface px-3 py-1 text-caption text-muted shadow-card">
              {copy.site.offline}
            </span>
          )}
          <p className="pointer-events-none absolute bottom-1 left-2 z-[5] text-[10px] text-muted">
            {core.kpis.source_line} · {copy.site.credit}
          </p>
        </>
      )}
      {children}
    </MapCtx.Provider>
  );
}

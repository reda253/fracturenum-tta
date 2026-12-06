// Typed loaders. Each file is fetched once and cached for the session.
import { useEffect, useState } from "react";
import type {
  Commune, CommuneGeo, CoreData, Costs, DemandGeo, Kpis, Pmedian, Reach, SimData, Simulator,
  SitesGeo, TypeProfile, Validation,
} from "./types";

const cache = new Map<string, Promise<unknown>>();

export function fetchJson<T>(name: string): Promise<T> {
  let p = cache.get(name);
  if (!p) {
    p = fetch(`${import.meta.env.BASE_URL}data/${name}`).then((r) => {
      if (!r.ok) throw new Error(`${name}: HTTP ${r.status}`);
      return r.json();
    });
    cache.set(name, p);
  }
  return p as Promise<T>;
}

export function assertShape(name: string, ok: boolean): void {
  if (!ok) throw new Error(`${name}: forme inattendue, relancer make web-data`);
}

export function buildCore(
  communes: Commune[], types: TypeProfile[], kpis: Kpis, geo: CommuneGeo,
): CoreData {
  assertShape("communes.json", Array.isArray(communes) && communes.length > 0 && "ivnc" in communes[0]);
  assertShape("communes.geojson", geo?.type === "FeatureCollection" && geo.features.length === communes.length);
  assertShape("types.json", Array.isArray(types) && types.length > 0);
  assertShape("kpis.json", typeof kpis?.n_communes === "number");
  return { communes, byCode: new Map(communes.map((c) => [c.code, c])), types, kpis, geo };
}

let corePromise: Promise<CoreData> | null = null;
export function loadCore(): Promise<CoreData> {
  corePromise ??= Promise.all([
    fetchJson<{ communes: Commune[] }>("communes.json"),
    fetchJson<{ types: TypeProfile[] }>("types.json"),
    fetchJson<Kpis>("kpis.json"),
    fetchJson<CommuneGeo>("communes.geojson"),
  ]).then(([c, t, k, g]) => buildCore(c.communes, t.types, k, g));
  return corePromise;
}

// The simulator numbers (120 KB) load first, so the big number shows quickly;
// the map layers (sites, reach sets, settlements, ~1 MB) follow.
export type SimNumbers = Pick<SimData, "simulator">;
export type SimMap = Pick<SimData, "sites" | "reach" | "demand">;

let numbersPromise: Promise<SimNumbers> | null = null;
export function loadSimNumbers(): Promise<SimNumbers> {
  numbersPromise ??= fetchJson<Simulator>("simulator.json").then((simulator) => {
    assertShape("simulator.json", !!simulator.scenarios?.restricted);
    return { simulator };
  });
  return numbersPromise;
}

let costsPromise: Promise<Costs> | null = null;
export function loadCosts(): Promise<Costs> {
  costsPromise ??= fetchJson<Costs>("costs.json").then((costs) => {
    assertShape("costs.json", !!costs.scenarios?.new && !!costs.scenarios?.existing);
    return costs;
  });
  return costsPromise;
}

let mapPromise: Promise<SimMap> | null = null;
export function loadSimMap(): Promise<SimMap> {
  mapPromise ??= Promise.all([
    fetchJson<SitesGeo>("sites.geojson"),
    fetchJson<Reach>("reach.json"),
    fetchJson<DemandGeo>("demand.geojson"),
  ]).then(([sites, reach, demand]) => {
    assertShape("reach.json", !!reach.sites && Array.isArray(reach.T_values));
    return { sites, reach, demand };
  });
  return mapPromise;
}

// tolerant: until the file exists, coverage mode must still work
export const loadPmedian = () =>
  fetchJson<Pmedian>("pmedian.json").catch(
    () => ({ rows: [], generated_at: "", source_commit: "" }) as Pmedian,
  );

export const loadValidation = () => fetchJson<Validation>("validation.json");

/** Hook around a loader: `null` while loading; rethrows to the error boundary on failure. */
export function useLoad<T>(loader: () => Promise<T>): T | null {
  const [value, setValue] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  useEffect(() => {
    let live = true;
    loader().then((v) => live && setValue(v), (e: Error) => live && setError(e));
    return () => { live = false; };
  }, [loader]);
  if (error) throw error;
  return value;
}

// Typed loaders. Each file is fetched once and cached for the session.
import { useEffect, useState } from "react";
import type {
  Commune, CommuneGeo, CoreData, DemandGeo, Kpis, Lscp, Reach, SimData, Simulator, SitesGeo,
  TypeProfile, Validation,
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

let simPromise: Promise<SimData> | null = null;
export function loadSim(): Promise<SimData> {
  simPromise ??= Promise.all([
    fetchJson<Simulator>("simulator.json"),
    fetchJson<SitesGeo>("sites.geojson"),
    fetchJson<Reach>("reach.json"),
    fetchJson<DemandGeo>("demand.geojson"),
    fetchJson<{ lscp: Lscp[] }>("lscp.json"),
  ]).then(([simulator, sites, reach, demand, l]) => {
    assertShape("simulator.json", !!simulator.scenarios?.restricted);
    assertShape("reach.json", !!reach.sites && Array.isArray(reach.T_values));
    return { simulator, sites, reach, demand, lscp: l.lscp };
  });
  return simPromise;
}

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

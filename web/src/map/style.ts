// DESIGN §5: the map style. Colours come from the tokens (copied here because
// MapLibre paint properties cannot read CSS variables).
import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";

export const C = {
  bg: "#F6F5F2", surface: "#FFFFFF", text: "#1B1F1E", line: "#E6E4DF", accent: "#0E6E64",
  sea: "#EAF1F0", vuln: ["#FDF1DE", "#F6C89A", "#E8935C", "#C25A2C", "#7E2A10"],
  zoneHigh: "#B3261E", zoneLow: "#2B5C8A", zoneNone: "#EEEEEE", grey: "#9AA09E",
};
// type 1 = least vulnerable -> --vuln-2 ... type 4 -> --vuln-5 (DESIGN §3)
export const TYPE_COLORS = [C.vuln[1], C.vuln[2], C.vuln[3], C.vuln[4]];

// AWS Open Data terrain tiles (Terrarium encoding, no key).
const TERRARIUM = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png";

export const CITIES: [string, number, number][] = [
  ["Tanger", -5.8128, 35.7595],
  ["Tétouan", -5.3684, 35.5889],
  ["Larache", -6.1559, 35.1932],
  ["Al Hoceïma", -3.9372, 35.2517],
  ["Chefchaouen", -5.2636, 35.1688],
  ["Ouezzane", -5.5833, 34.7968],
];

export type MapMode = "ivnc" | "type" | "zone" | "sim";

/** `score`: colour by one axis (A..D) instead of the global score, same 5-class scale. */
export function fillColor(mode: MapMode, score?: "A" | "B" | "C" | "D" | null): ExpressionSpecification | string {
  switch (mode) {
    case "ivnc": {
      const prop = score ? `class_${score}` : "ivnc_class";
      return ["match", ["get", prop], 1, C.vuln[0], 2, C.vuln[1], 3, C.vuln[2], 4, C.vuln[3], C.vuln[4]];
    }
    case "type":
      return ["match", ["get", "type"], 1, TYPE_COLORS[0], 2, TYPE_COLORS[1], 3, TYPE_COLORS[2], TYPE_COLORS[3]];
    case "zone":
      return ["match", ["get", "zone"], "vulnerable", C.zoneHigh, "favorisee", C.zoneLow, C.zoneNone];
    case "sim":
      return C.surface;
  }
}

export const fillOpacity = (base: number): ExpressionSpecification => [
  "case",
  ["boolean", ["feature-state", "hidden"], false], 0,
  ["boolean", ["feature-state", "dim"], false], 0.15,
  base,
];

export function baseStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      terrain: {
        type: "raster-dem", tiles: [TERRARIUM], encoding: "terrarium", tileSize: 256, maxzoom: 12,
        attribution: "Relief : Mapzen Terrain Tiles (AWS Open Data)",
      },
      hill: { type: "raster-dem", tiles: [TERRARIUM], encoding: "terrarium", tileSize: 256, maxzoom: 12 },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": C.bg } },
    ],
  };
}

/** Bounding box of any GeoJSON geometry, as [[w, s], [e, n]]. */
export function bboxOf(geom: GeoJSON.Geometry): [[number, number], [number, number]] {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  const walk = (c: unknown): void => {
    if (typeof (c as number[])[0] === "number") {
      const [x, y] = c as number[];
      if (x < w) w = x; if (x > e) e = x; if (y < s) s = y; if (y > n) n = y;
    } else (c as unknown[]).forEach(walk);
  };
  if (geom.type === "GeometryCollection") geom.geometries.forEach((g) => walk(bboxOf(g)));
  else walk(geom.coordinates);
  return [[w, s], [e, n]];
}

/** Centre and zoom that fit a lon/lat box inside the padded viewport (top-down,
 *  Web Mercator). MapLibre 6's cameraForBounds also folds in pitch and the
 *  current padding, which zooms far too wide for our pitched views. */
export function fitBox(
  box: [[number, number], [number, number]], width: number, height: number,
  pad: { top: number; bottom: number; left: number; right: number }, pitchBonus = 0,
): { center: [number, number]; zoom: number } {
  const [[w, s], [e, n]] = box;
  const merc = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
  const dx = (e - w) / 360;                       // fraction of the world width
  const dy = (merc(n) - merc(s)) / (2 * Math.PI); // fraction of the world height
  const aw = Math.max(80, width - pad.left - pad.right);
  const ah = Math.max(80, height - pad.top - pad.bottom);
  const zoom = Math.log2(Math.min(aw / (512 * dx), ah / (512 * dy))) + pitchBonus;
  const cy = (merc(n) + merc(s)) / 2;
  const lat = (Math.atan(Math.exp(cy)) * 360) / Math.PI - 90;
  return { center: [(w + e) / 2, lat], zoom: Math.min(zoom, 11) };
}

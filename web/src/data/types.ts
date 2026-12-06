// Shapes of web/public/data/*.json, written by src/export_web.py (plan_website.md §3).
import type { FeatureCollection, Geometry, Point } from "geojson";

export type Axis = "A" | "B" | "C" | "D";
export type Zone = "vulnerable" | "favorisee" | "aucune";
export interface Stamp { generated_at: string; source_commit: string }

export interface Indicator {
  key: string; label_fr: string; value: number; unit: string;
  status: "observé" | "estimé" | "faible échantillon";
}
/** One of the 21 indicators of the score: score 0-100 (100 = most fragile), weight in its sector. */
export interface BreakdownItem {
  key: string; label_fr: string; value: number | null; unit: string;
  score: number | null; weight: number; rank: number | null;
}
export interface Commune {
  code: string; name: string; province: string; pop: number; is_rural: boolean;
  ivnc: number; ivnc_class: number; rank: number; rank_p05: number; rank_p95: number;
  top20_probability: number; robust_top20: boolean;
  axes: Record<Axis, number>; weakest_axis: Axis;
  type: number; type_label: string; transitional: boolean; zone: Zone;
  indicators: Indicator[];
  breakdown?: Record<Axis, BreakdownItem[]>;
  history: {
    comm_deprived_2014: number | null; comm_deprived_2024: number | null;
    poverty_2014: number | null; poverty_2024: number | null;
  };
}
export interface TypeProfile {
  type: number; label: string; policy: string; n_communes: number; population: number;
  mean_ivnc: number; axes: Record<Axis, number>; province_main: string; provinces: string;
}
export interface StrategyArrays {
  covered_pop: number[]; covered_vulnerable_pop: number[];
  coverage_pct: number[]; coverage_pct_pop: number[]; site_ids?: string[][];
}
export type Strategy = "mclp" | "largest_towns" | "capitals" | "random";
export interface Simulator extends Stamp {
  n_max: number; T_values: number[]; strategies: Record<Strategy, string>;
  default: { candidates: string; T: number; weighting: string; N: number };
  scenarios: Record<string, Record<string, Record<string, Record<Strategy, StrategyArrays>>>>;
}
export interface PmedianRow {
  weighting: string; N: number; mean_min: number; mean_min_reached: number;
  coverage15_pop_pct: number; coverage15_weight_pct: number;
  mclp_mean_min: number; mclp_mean_min_reached: number; mclp_coverage15_pop_pct: number;
  mean_min_common: number; mclp_mean_min_common: number; common_pop_pct: number;
  shared_with_mclp: number; site_ids: string[];
}
export interface Pmedian extends Stamp { rows: PmedianRow[] }
export interface Reach extends Stamp {
  T_values: number[];
  sites: Record<string, { d: number[]; t: number[] }>;
}
export type CostScenario = "new" | "existing";
export interface CostSource {
  project: string; place: string; province: string; year: number;
  cost_mad: number; covers: string; scenario: CostScenario; url: string;
}
export interface Costs {
  currency: "MAD";
  scenarios: Record<CostScenario, { low: number; high: number; n_sources: number }>;
  sources: CostSource[];
}
export interface Lscp {
  candidates: string; T: number; weighting: string;
  n_sites_100pct: number; n_sites_99pct: number; coverable_pct_pop: number;
}
export interface Kpis extends Stamp {
  n_communes: number; population: number; high_vuln_communes: number; high_vuln_population: number;
  province_most: { name: string; ivnc: number }; province_least: { name: string; ivnc: number };
  province_gap: number; provinces: { name: string; ivnc: number }[];
  gender_gap_pts: number; gender_gap_status: string;
  ivnc_classes: { class: number; min: number; max: number; n: number; color: string }[];
  palette: string[]; axis_labels: Record<Axis, string>; source_line: string;
  bbox: [number, number, number, number];
}
export interface Validation extends Stamp {
  points: {
    code: string; name: string; ivnc: number; poverty_2024: number | null;
    comm_deprived_2024: number | null; is_rural: boolean;
  }[];
  correlations: {
    target: string; label_fr: string; group: string; n: number; spearman: number;
    ci_low: number; ci_high: number; independent: boolean; agrees: boolean;
  }[];
  provincial: { province: string; ivnc: number; internet_pct: number }[];
  provincial_spearman: number | null;
}
export type CommuneGeo = FeatureCollection<Geometry, { code: string }> & Stamp & {
  provinces: FeatureCollection<Geometry, { province: string }>;
};
export type SitesGeo = FeatureCollection<Point, {
  site_id: string; class: string; name: string; code_commune: string; commune: string;
}>;
export type DemandGeo = FeatureCollection<Point, { i: number; pop: number; code_commune: string }>;

export interface CoreData {
  communes: Commune[]; byCode: Map<string, Commune>; types: TypeProfile[];
  kpis: Kpis; geo: CommuneGeo;
}
export interface SimData {
  simulator: Simulator; sites: SitesGeo; reach: Reach; demand: DemandGeo; lscp: Lscp[];
}

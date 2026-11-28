// French number formatting and accent-insensitive search.
const intFmt = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });

export const fmtInt = (n: number) => intFmt.format(Math.round(n));
export const fmtDec = (n: number, d = 1) =>
  new Intl.NumberFormat("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
export const fmtSigned = (n: number) => (n >= 0 ? "+" : "−") + fmtInt(Math.abs(n));
/** Populations to the nearest hundred, also while a number animates (DESIGN §1.4). */
export const fmtPop = (n: number) => fmtInt(Math.round(n / 100) * 100);
export const fmtPopSigned = (n: number) => (n >= 0 ? "+" : "−") + fmtPop(Math.abs(n));

/** "Chefchaouen" and "chefchaouen", "M'diq" and "mdiq" compare equal. */
export const fold = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[’'\-]/g, "")
    .replace(/\s+/g, " ").toLowerCase().trim();

export function search<T extends { name: string }>(items: T[], q: string, limit = 8): T[] {
  const f = fold(q);
  if (!f) return [];
  const starts = items.filter((c) => fold(c.name).startsWith(f));
  const has = items.filter((c) => !starts.includes(c) && fold(c.name).includes(f));
  return [...starts, ...has].slice(0, limit);
}

/** Uncertainty in words (DESIGN §1.4), from the Monte Carlo top-20 probability. */
export function top20Sentence(p: number): string | null {
  const k = Math.round(p * 10);
  if (k <= 0) return null;
  if (k >= 10) return "Parmi les 20 plus vulnérables dans toutes les simulations";
  return `Parmi les 20 plus vulnérables dans ${k} simulation${k > 1 ? "s" : ""} sur 10`;
}

/** Byte-order mark, so Excel opens the CSV as UTF-8. */
const BOM = String.fromCharCode(0xfeff);

export function toCsv(rows: Record<string, string | number | null>[]): string {
  if (!rows.length) return "";
  const cols = Object.keys(rows[0]);
  const cell = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return BOM + [cols.join(";"), ...rows.map((r) => cols.map((c) => cell(r[c])).join(";"))].join("\n");
}

export function downloadText(name: string, text: string, type = "text/csv;charset=utf-8"): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

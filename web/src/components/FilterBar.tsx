// 64-px bar: page title, filters written to the URL query, Partager / Exporter.
import type { ReactNode } from "react";
import { useSearchParams } from "react-router";
import { copy } from "../copy.fr";
import { downloadText, toCsv } from "../data/format";
import { useToast } from "./Toast";

export function FilterBar({ title, children, exportRows, exportName = "fracturenum.csv" }: {
  title: string; children?: ReactNode;
  exportRows?: () => Record<string, string | number | null>[]; exportName?: string;
}) {
  const toast = useToast();
  const share = async () => {
    try { await navigator.clipboard.writeText(window.location.href); toast(copy.site.linkCopied); }
    catch { toast(window.location.href); }
  };
  const doExport = () => {
    if (!exportRows) return;
    downloadText(exportName, toCsv(exportRows()));
    toast(copy.site.csvDone);
  };
  return (
    <header className="pointer-events-auto relative z-20 flex h-16 items-center gap-4 border-b border-line bg-surface px-6">
      <h1 className="truncate text-h2 font-medium">{title}</h1>
      <div className="ml-2 flex items-center gap-3">{children}</div>
      <div className="ml-auto flex items-center gap-2">
        <button type="button" onClick={share}
                className="rounded-full border border-line px-4 py-1.5 text-label font-medium hover:bg-bg">
          {copy.site.share}
        </button>
        {exportRows && (
          <button type="button" onClick={doExport}
                  className="rounded-full bg-accent px-4 py-1.5 text-label font-medium text-white hover:brightness-110">
            {copy.site.export}
          </button>
        )}
      </div>
    </header>
  );
}

/** A select bound to a URL query parameter (shared links restore the view). */
export function QuerySelect({ param, label, options, allLabel }: {
  param: string; label: string; options: string[]; allLabel: string;
}) {
  const [params, setParams] = useSearchParams();
  const value = params.get(param) ?? "";
  return (
    <label className="flex items-center gap-2 text-label text-muted">
      <span className="hidden lg:inline">{label}</span>
      <select
        value={value}
        onChange={(e) => {
          const next = new URLSearchParams(params);
          if (e.target.value) next.set(param, e.target.value); else next.delete(param);
          setParams(next, { replace: true });
        }}
        className="rounded-[12px] border border-line bg-surface px-3 py-1.5 text-label text-ink"
      >
        <option value="">{allLabel}</option>
        {options.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
}

export function useQueryParam(param: string): string | null {
  const [params] = useSearchParams();
  return params.get(param) || null;
}

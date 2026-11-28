// 64-px bar: page title and filters written to the URL query (shared links restore the view).
import type { ReactNode } from "react";
import { useSearchParams } from "react-router";

export function FilterBar({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className="pointer-events-auto relative z-20 flex h-16 items-center gap-4 border-b border-line bg-surface px-6">
      <h1 className="truncate text-h2 font-medium">{title}</h1>
      <div className="ml-2 flex items-center gap-3">{children}</div>
    </header>
  );
}

/** A select bound to a URL query parameter. */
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

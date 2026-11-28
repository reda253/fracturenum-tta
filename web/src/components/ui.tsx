// Small shared components: Badge, Skeleton, SourceLine, Card helpers, ErrorBoundary.
import { Component, type ReactNode } from "react";
import { copy } from "../copy.fr";
import { C } from "../map/style";

const LEVEL_BG = ["var(--vuln-1)", "var(--vuln-2)", "var(--vuln-3)", "var(--vuln-4)", "var(--vuln-5)"];

/** Badges always carry text: colour is never the only signal (DESIGN §3). */
export function Badge({ children, tone = "neutral", bg }: {
  children: ReactNode; tone?: "neutral" | "accent" | "dark" | "light"; bg?: string;
}) {
  const styles: Record<string, string> = {
    neutral: "bg-bg text-ink",
    accent: "bg-accent-soft text-accent",
    dark: "text-white",
    light: "text-ink",
  };
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-caption font-medium ${styles[tone]}`}
      style={bg ? { background: bg } : undefined}
    >
      {children}
    </span>
  );
}

/** IVNC level badge, « Très élevée » … « Faible », coloured by quintile. */
export function LevelBadge({ ivncClass }: { ivncClass: number }) {
  const i = Math.min(Math.max(ivncClass, 1), 5) - 1;
  return <Badge tone={i >= 3 ? "dark" : "light"} bg={LEVEL_BG[i]}>{copy.levels[i]}</Badge>;
}

export function ZoneBadge({ zone }: { zone: string }) {
  if (zone === "aucune") return null;
  const bg = zone === "vulnerable" ? C.zoneHigh : C.zoneLow;
  return <Badge tone="dark" bg={bg}>{copy.zoneLabels[zone]}</Badge>;
}

export function Skeleton({ className = "", style }: { className?: string; style?: React.CSSProperties }) {
  return <div className={`skeleton ${className}`} style={style} aria-hidden />;
}

export function SourceLine({ text }: { text: string }) {
  return <p className="text-caption text-muted">{text}</p>;
}

export function Chevron({ className = "" }: { className?: string }) {
  return (
    <svg className={`chev ${className}`} width="14" height="14" viewBox="0 0 16 16" aria-hidden>
      <path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" className="card m-8 max-w-lg">
        <h2 className="text-h2 font-medium">{copy.site.error}</h2>
        <p className="mt-2 text-muted">{copy.site.errorHint}</p>
        <pre className="mt-4 overflow-auto text-caption text-muted">{this.state.error.message}</pre>
      </div>
    );
  }
}

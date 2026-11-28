// transitions.dev « Accordion »: grid-rows height animation and a chevron that turns.
import { useId, useState, type ReactNode } from "react";

export function AccordionItem({ title, children, defaultOpen = false }: {
  title: string; children: ReactNode; defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  return (
    <section className="border-b border-line last:border-0">
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
          className="flex w-full items-center justify-between gap-4 py-5 text-left text-h2 font-medium"
        >
          {title}
          <svg width="18" height="18" viewBox="0 0 16 16" aria-hidden
               className="shrink-0 text-muted transition-transform duration-300 ease-[var(--ease-out)]"
               style={{ transform: open ? "rotate(180deg)" : "none" }}>
            <path d="M3 6l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </button>
      </h2>
      <div
        id={id}
        className="grid transition-[grid-template-rows] duration-300 ease-[var(--ease-out)] motion-reduce:transition-none"
        style={{ gridTemplateRows: open ? "1fr" : "0fr" }}
      >
        <div className="overflow-hidden" inert={!open}>
          <div className="pb-6">{children}</div>
        </div>
      </div>
    </section>
  );
}

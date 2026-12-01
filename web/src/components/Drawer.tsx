// « Comment c'est calculé ? » (transitions.dev « Panel reveal »): slides in from the right, 420 px.
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router";
import { copy } from "../copy.fr";
import { EASE_IN, EASE_OUT, T } from "../motion/variants";
import { Chevron } from "./ui";

export function Drawer({ open, onClose, title = copy.site.how, children, wide = false }: {
  open: boolean; onClose: () => void; title?: string; children: ReactNode; wide?: boolean;
}) {
  const reduce = useReducedMotion();
  const closeBtn = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  // Rendered on <body>: inside a page the drawer would inherit the overlay's
  // pointer-events: none (wheel and clicks went to the map) and its transform.
  return createPortal(
    <AnimatePresence>
      {open && (
        <>
          <motion.div key="veil" className="fixed inset-0 z-40 bg-black/10" onClick={onClose}
                      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.aside
            key="drawer"
            role="dialog"
            aria-modal="true"
            aria-label={title}
            className={`fixed inset-y-0 right-0 z-50 flex ${wide ? "w-[780px]" : "w-[420px]"} max-w-full flex-col gap-4 overflow-y-auto overscroll-contain bg-surface p-8 shadow-hover`}
            initial={reduce ? { opacity: 0 } : { x: "100%" }}
            animate={reduce ? { opacity: 1 } : { x: 0, transition: { duration: T.slow, ease: EASE_OUT } }}
            exit={reduce ? { opacity: 0 } : { x: "100%", transition: { duration: 0.28, ease: EASE_IN } }}
          >
            <div className="flex items-start justify-between gap-4">
              <h2 className="text-h2 font-medium">{title}</h2>
              <button ref={closeBtn} type="button" onClick={onClose} aria-label={copy.site.close}
                      className="rounded-full px-2 text-h2 text-muted hover:text-ink">×</button>
            </div>
            <div className="flex flex-col gap-3 text-body">{children}</div>
            <Link to="/methode" className="learn-more mt-auto" onClick={onClose}>
              {copy.nav.methode} <Chevron />
            </Link>
          </motion.aside>
        </>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export function HowButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="learn-more text-label">
      {copy.site.how} <Chevron />
    </button>
  );
}

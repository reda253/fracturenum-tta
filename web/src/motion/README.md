# Motion

Timings and easings live in [variants.ts](variants.ts) (DESIGN.md §7.1). Components import them; they never write a duration themselves.

## Credit

Several interactions are adapted from the free tier of [transitions.dev](https://transitions.dev/library.html). Its licence allows free use and modification in a project; it forbids redistributing the library itself. We do not copy the library: each effect is re-implemented with Motion and our tokens, and the source name is kept in a comment next to the code.

| transitions.dev name | Where |
|---|---|
| Texts reveal | `components/TextReveal.tsx` |
| Number pop-in, Spinning counter, Number subtle change | `components/AnimatedNumber.tsx` |
| Skeleton loader and reveal | `components/Skeleton.tsx`, `.skeleton` in `styles/index.css` |
| Tooltip open/close | `map/MapTooltip.tsx` |
| Panel reveal, Modal open/close | `variants.ts` (`panel`), `components/CommuneCard.tsx`, `components/Drawer.tsx` |
| Card resize | `components/TypeCard.tsx` |
| Tabs sliding | `components/PillTabs.tsx` |
| Magnetic slider | `components/Slider.tsx` |
| Accordion | `components/Accordion.tsx` |
| Toast open/close | `components/Toast.tsx` |
| Learn more hover | `.learn-more` in `styles/index.css` |
| 3D tilt | `components/TypeCard.tsx` |
| Icon swap | `components/Sidebar.tsx` |
| Page side-by-side | `variants.ts` (`pageSlide`) |

## Rules (DESIGN §7.6)

- `prefers-reduced-motion: reduce`: no intro, no camera flights, no counters, no tilt. Use `useReducedMotion()` from `motion/react`.
- Animate `transform` and `opacity` only.
- Animate on mount, never on a filter change. Only a changed number uses « Number subtle change », from its previous value.

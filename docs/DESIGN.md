# DESIGN — FractureNum TTA website

The design system, page layouts and motion rules of the public website (`web/`). The build plan is in [plan_website.md](plan_website.md). The interface is in French, so every UI string below is quoted in French.

**Visual reference:** Dribbble, *World Risk Map Environmental Intelligence Dashboard* by Juice Lab ([link](https://dribbble.com/shots/27690639-World-Risk-Map-Environmental-Intelligence-Dashboard)). We take its structure and its calm, light look, not its content or its colours.

**Motion reference:** [transitions.dev](https://transitions.dev/library.html), free tier only. Its licence allows free use and modification in our project; it forbids only redistributing the library itself. Keep a credit line in `web/src/motion/README.md`.

---

## 1. Principles

1. **One question per page, one hero visual per page.** If a page needs two maps, it is two pages.
2. **Plain French, no jargon on screen.** No ρ, FDR, ARI, LISA, HH/LL or MCLP in the main view. Every technical detail goes in a « Comment c'est calculé ? » drawer or on the Méthode page.
3. **The map first.** The territory is the story. On a relief map, the dark orange sits on the Rif mountains: the jury sees axis D (enclavement) without reading anything.
4. **Honest numbers.**
   - Round populations to the nearest hundred (rule of [plan_optimisation.md](plan_optimisation.md)).
   - Say uncertainty in words, e.g. « Parmi les 20 plus vulnérables dans 9 simulations sur 10 », not « IC 90 % ».
   - Every figure on screen comes from `web/public/data/`; none is typed by hand.
5. **Calm by default.** White space, few colours, thin type. Motion explains a change; it never decorates.

---

## 2. What we take from the reference

What the reference shows:
- A near-white page.
- A 3D shaded-relief map filling the screen, regions coloured by risk.
- Floating white cards with soft shadows over the lower part of the map.
- A slim icon sidebar, a filter bar on top, and Share / Export buttons.

| Reference widget | FractureNum version | Page |
|---|---|---|
| Detail card « Egypt Operations, 85/100 » + mini map + 3 badges | **CommuneCard**: « Tamorot — IVNC 74/100 », type badge, priority-zone badge, weakest axis, « Voir la fiche → » | Accueil, Ma commune |
| « Top Risk Regions » list with High / Moderate badges and a score /100 | **RankList**: 10 most vulnerable communes, badges « Très élevé » / « Élevé », IVNC /100 | Accueil |
| Big number « 1248 Total Assets » + distribution bars | **KpiCard** + bars by type or by axis | Accueil, Profils |
| Filter bar (region, asset, risk type, period) | **FilterBar**: Province · Type · Axe · Pondération | All map pages |
| Share / Export | « Exporter » (CSV of the current view) + « Partager » (copy the URL with its filters) | All pages |
| 12-month risk trend | **Replaced** by a « 2014 → 2024 » before/after chart (communication deprivation and poverty, the only dated series we have) | Ma commune, Méthode |
| Green / yellow / red regions | **Our orange vulnerability scale** (§3), the same as in the report and figures | All maps |

---

## 3. Design tokens

Defined once in `web/src/styles/tokens.css` and mirrored in the Tailwind theme. Never hard-code a colour or a size in a component.

### Colours

| Token | Value | Use |
|---|---|---|
| `--bg` | `#F6F5F2` | page background (warm off-white) |
| `--surface` | `#FFFFFF` | cards, sidebar, filter bar |
| `--text` | `#1B1F1E` | main text |
| `--muted` | `#6B7270` | labels, captions, sources |
| `--line` | `#E6E4DF` | borders, separators |
| `--accent` | `#0E6E64` | teal: active nav, links, sites on the simulator map, focus ring |
| `--accent-soft` | `#E3F0EE` | active pill background, selected row |
| `--sea` | `#EAF1F0` | sea on the map |
| `--vuln-1` … `--vuln-5` | `#FDF1DE` `#F6C89A` `#E8935C` `#C25A2C` `#7E2A10` | IVNC quintiles, light = least vulnerable (`config.VULN_PALETTE`) |
| `--zone-high` | `#B3261E` | « zone vulnérable groupée » (Zones page only) |
| `--zone-low` | `#2B5C8A` | « zone favorisée groupée » (Zones page only) |
| `--zone-none` | `#EEEEEE` | « sans regroupement » |
| `--ok` / `--warn` | `#2E7D4F` / `#B26A00` | toasts, status |

- **The 4 types** use `--vuln-2`, `--vuln-3`, `--vuln-4` and `--vuln-5`, in the type order (type 1 = least vulnerable).
- **Badges** always carry text, because colour is never the only signal.
- **Contrast:** text on `--vuln-4` and `--vuln-5` is white; on `--vuln-1` to `--vuln-3` it is `--text`. Every pair must pass WCAG AA.

### Typography

- **IBM Plex Sans** for the interface, **IBM Plex Mono** for every number (scores, populations, percentages), so figures line up in tables.
- Self-host both fonts in `web/public/fonts/`, because the pitch demo runs offline.

| Role | Size / line height | Weight |
|---|---|---|
| Display (hero numbers, intro title) | 64 / 68 | 300 |
| H1 page title | 44 / 50 | 300 |
| H2 card title | 20 / 26 | 500 |
| Body | 16 / 24 | 400 |
| Label, badge | 14 / 20 | 500 |
| Caption, source | 12 / 16 | 400, `--muted` |

### Shape, depth, spacing

- **Radius:** 16 px for cards, 12 px for inputs, 999 px for pills and badges.
- **Shadow (cards):** `0 8px 30px rgba(16, 35, 31, .08)`. **Hover:** `0 14px 40px rgba(16, 35, 31, .12)`, plus a 2-px lift.
- **Spacing:** 8-px grid (4 / 8 / 12 / 16 / 24 / 32 / 48 / 64). Card padding 24 px.
- **Glass effect:** none, because blur on top of a WebGL map drops frames. Cards are solid white.

### Layout

```
┌──────┬─────────────────────────────────────────────────────────────┐
│      │  FilterBar (64 px): titre de page · Province · Type · Axe ·  │
│ Side │  Pondération                        Partager  Exporter       │
│ bar  ├─────────────────────────────────────────────────────────────┤
│ 72px │                                                             │
│ icons│           MAP (full-bleed, 3D relief)                        │
│      │                                     ┌───────────────┐       │
│      │                                     │ CommuneCard   │       │
│      │  ┌────────────┐ ┌──────────┐ ┌──────┴───────────────┘       │
│      │  │ KpiCard    │ │ RankList │ │ chart card       │           │
│      │  └────────────┘ └──────────┘ └──────────────────┘           │
└──────┴─────────────────────────────────────────────────────────────┘
```

- **Sidebar:** 72 px, white, one icon per page with a tooltip. The active page shows a teal icon on `--accent-soft`, and a 3-px teal bar on the left.
- **Breakpoints:** 1440 (design target) / 1024 / 768.
  - **Under 1024:** the bottom cards become a horizontal scroller.
  - **Under 768:** the sidebar becomes a bottom tab bar, the map is 60 vh and the cards stack under it.

---

## 4. Components

Every component exists in `web/src/components/` with these states: default, hover, active or selected, loading (skeleton), empty.

| Component | Content | Notes |
|---|---|---|
| **KpiCard** | label, big number (Mono, Display), one-line context, optional mini chart | The number counts up on first load only (§7) |
| **CommuneCard** | name, province, IVNC /100 in a ring, 3 badges (type, zone, weakest axis), one sentence of recommended action, « Voir la fiche → » | Opens on map click; closes on Esc or ✕ |
| **RankList + Badge** | rank, commune, badge « Très élevé » (`--vuln-5`) / « Élevé » (`--vuln-4`), IVNC | Row hover highlights the commune on the map |
| **TypeCard** | type name, n communes, population, 4 mini axis bars, policy sentence | Expands in place to show the provinces (§7, Card resize) |
| **AxisRadar** | 4 axes (« Réseau », « Compétences », « Conditions de vie », « Enclavement »), commune vs regional median | ECharts radar, 2 series only |
| **CoverageBars** | horizontal bars « Notre choix » vs « Grandes villes » / « Chefs-lieux » / « Hasard », in people | The gain sits on the bar in people: « +278 600 » |
| **MarginalCurve** | population covered against N, marker at the current N | The elbow is annotated: « Au-delà, chaque centre rapporte peu » |
| **FilterBar** | page title + selects + Partager / Exporter | Filters write to the URL query, so a shared link restores the view |
| **PillTabs** | 2–4 options in a pill with a sliding indicator | T = 15 / 30 min; « Vulnérables » / « Toute la population » |
| **Slider** | N from 1 to 30, ticks at 5/10/20/30, current value bubble | Keyboard: arrows ±1, PageUp/Down ±5 |
| **Drawer** | « Comment c'est calculé ? »: 3–6 lines of method, link to Méthode | Slides from the right, 420 px |
| **Toast** | « Fichier CSV téléchargé », « Lien copié » | Bottom centre, 3 s |
| **Skeleton** | grey blocks with a soft pulse, same size as the final content | No layout shift when the content arrives |
| **MapLegend** | 5 quintile swatches with ranges, title « Vulnérabilité numérique (IVNC) » | Bottom-left of the map |

---

## 5. Map style

- **Engine:** MapLibre GL JS through `react-map-gl`.
  - 3D terrain from the free AWS Terrarium tiles (no API key), exaggeration 1.5.
  - Hillshade layer at 0.35 opacity, light from the north-west.
- **Base:** no commercial basemap. Land in `--surface`, sea in `--sea`, province outlines `#1B1F1E` at 0.6 px and 50 % opacity, commune outlines `--line`. No roads and no labels, except a handful of city names (Tanger, Tétouan, Larache, Al Hoceïma, Chefchaouen, Ouezzane).
- **Communes:**
  - fill by IVNC quintile (`--vuln-1` to `--vuln-5`) at 0.85 opacity, draped on the terrain;
  - hover: 2-px `--accent` outline and a tooltip (name, IVNC, rank);
  - selected: 3-px outline, the camera eases to it, CommuneCard opens.
- **Default camera:** fitted to `config.TTA_BBOX`, pitch 45°, bearing −15°.
- **« 2D »** toggle at the bottom-right: pitch 0, terrain off. It is the fallback on a slow laptop.
- **Simulator layers:**
  - chosen sites: teal dots (8 px) with a white ring;
  - settlements reached: `--vuln-4` dots, sized by population;
  - settlements not reached: grey dots at 40 % opacity.
- **Never on the map:** douar points or any coordinate from the confidential Datathon XY file.

---

## 6. Pages

Six pages, in sidebar order. Each states its question, its layout, its data and its empty or loading state. Routes are in French.

### 6.1 Accueil: « La fracture numérique en un coup d'œil » (`/`)

- **Question:** how serious is the problem, and where is it?
- **Data:** `communes.json`, `communes.topojson`, `kpis.json`.

```
┌ FilterBar: « Vue d'ensemble » · Province · Partager · Exporter ─────────────┐
│                                                                             │
│                3D relief map, communes coloured by IVNC                      │
│                                                  ┌──────────────────────┐   │
│                                                  │ CommuneCard (on click)│  │
│  ┌──────────────────────┐ ┌────────────────────┐ └──────────────────────┘   │
│  │ KPI ×4 (2×2)         │ │ RankList top 10    │ ┌──────────────────────┐   │
│  │ 34 communes enclavées│ │ 1 Tamorot  Très él.│ │ Bars by type          │  │
│  │ 418 000 habitants    │ │ 2 …                │ │ (communes, population)│  │
│  └──────────────────────┘ └────────────────────┘ └──────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **The 4 KPIs:**
  1. highly vulnerable communes (IVNC class 5);
  2. people living in them;
  3. the gap between the most and the least vulnerable province;
  4. the gender gap in internet use.
- **One sentence above the KPIs:** « Deux TTA : un littoral connecté, un Rif enclavé. »
- **Plays the intro sequence on first visit** (§7.3).

### 6.2 Ma commune: « Où en est ma commune ? » (`/commune/:code`)

- **Question:** a mayor or a governor looks at their own commune.
- **Data:** `communes.json`, `types.json`.
- **Layout:**
  - **left 40 %:** search box (accent-insensitive: « chefchaouen » finds « Chefchaouen »), then the CommuneCard in large format;
  - **right 60 %:** the AxisRadar, the 2014 → 2024 chart, and 6–8 indicators written as sentences.
- **Indicator examples:** « 38 % des 10 ans et plus ne savent pas lire », « Centre de santé à 14 min en voiture », « 61 % des habitants utilisent Internet (estimation) ». Each sentence has a small « observé » / « estimé » tag, read from the `flag_*` columns.
- **Uncertainty, in words:** « Parmi les 20 plus vulnérables dans 9 simulations sur 10 » (from `top20_probability`).
- **Bottom:** « Action recommandée » (type policy) and « Communes voisines du même type ».

### 6.3 Profils: « 4 visages de la fracture » (`/profils`)

- **Question:** not every vulnerable commune needs the same solution. What kinds are there?
- **Data:** `types.json`, `communes.json`.
- **Layout:** 4 TypeCards in a row, with the type map below.
  - **Hovering a card** highlights its communes on the map.
  - **Clicking a card** expands it (provinces, 3 example communes).
- **Card wording, persona style:** « Enclavé et sous-équipé — 34 communes du Rif, 418 000 habitants → unités mobiles et centres de proximité ».
- **Footnote** (muted, in the drawer): types are tendencies; 26 communes sit between two types.

### 6.4 Zones prioritaires: « Où la vulnérabilité se concentre » (`/zones`)

- **Question:** where do vulnerable communes cluster, so that one provincial or inter-commune programme makes sense?
- **Data:** `communes.json` (field `zone`).
- **Map:** 3 plain classes only: « zone vulnérable groupée » (`--zone-high`), « zone favorisée groupée » (`--zone-low`), « sans regroupement » (`--zone-none`).
- **Takeaway card:** « 11 communes du Rif, 142 400 habitants, forment un bloc : un programme commun coûte moins cher que 11 actions séparées. »
- **Side list:** the communes of the vulnerable block, with their province.
- **Never shown:** HH/LL/HL/LH labels and p-values; they live on the Méthode page.

### 6.5 Simulateur: « Où ouvrir les centres de proximité ? » (`/simulateur`), the pitch demo

- **Question:** with N centres, where do we put them, and how many people do we reach?
- **Data:** `simulator.json`, `sites.geojson`, `reach.json`, `demand.geojson`, `lscp.json`.

```
┌ Controls (280 px) ┬──────────── map ─────────────┬ Results (360 px) ─────┐
│ Nombre de centres │                               │  2 762 600            │
│ ●────────── 10    │   teal dots = centres         │  habitants à moins    │
│                   │   orange dots = reached       │  de 15 min            │
│ Temps d'accès     │   grey dots = not reached     │                       │
│ [15 min][30 min]  │                               │ CoverageBars          │
│                   │                               │ Notre choix ███████   │
│ Priorité          │                               │ Grandes villes █████  │
│ [Vulnérables]     │                               │ → +278 600 personnes  │
│ [Toute la pop.]   │                               │                       │
│                   │                               │ MarginalCurve (•N)    │
│ « Comment c'est   │                               │                       │
│ calculé ? »       │                               │ Liste des sites ↓ CSV │
└───────────────────┴───────────────────────────────┴───────────────────────┘
```

- **Controls:**
  - default N = 10, T = 15 min, priority « Vulnérables » (IVNC weighting, the main run);
  - the candidate set is always « restricted » on screen; the drawer mentions the « all » variant.
- **Big number:** people reached (`covered_pop`).
  - Line under it: « dont X habitants des communes les plus vulnérables » (`covered_vulnerable_pop`).
  - Comparison line: the gain over the **best** naive rule at the same N, in people.
- **Cost line, from LSCP:** « Couvrir tous les habitants atteignables demanderait 139 centres. »
- **Site list:** name, class (« Poste », « École », « Maison des jeunes », …), commune; « Exporter CSV ».

### 6.6 Méthode et données (`/methode`)

- **Audience:** the jury and the HCP.
- **Data:** `validation.json`, `kpis.json`, static text.
- **Accordion sections:**
  - « Les 6 sources », with a pipeline diagram: 6 sources → 1 table → indice → profils → centres;
  - « L'indice en 4 axes »;
  - « Validation »: one sentence plus the scatter plot, e.g. « L'indice concorde avec la pauvreté mesurée par le HCP (ρ = 0,81) ». Here, and only here, the technical vocabulary is allowed;
  - « Limites »;
  - « Téléchargements »: CSV, GeoJSON, rapport PDF, dépôt Git;
  - « Notebooks »: links to the HTML exports.
- **Footer on every page:** « Source : HCP RGPH 2024, Ookla, OSM, Copernicus — calculs FractureNum » (`config.SOURCE_LINE`).

---

## 7. Motion

**Engine:** Motion (`motion/react`) for component and page animation; MapLibre `flyTo` / `easeTo` for the camera. Shared variants live in `web/src/motion/variants.ts`, so every page uses the same timings.

### 7.1 Timing and easing

| Token | Value | Use |
|---|---|---|
| `fast` | 150 ms | hover, tooltip out, button press |
| `base` | 250 ms | tooltip in, pills, toasts |
| `slow` | 400 ms | cards, panels, page transitions |
| `story` | 700 ms | intro steps, camera moves |
| `ease-out` | `cubic-bezier(.22, 1, .36, 1)` | everything that enters |
| `ease-in` | `cubic-bezier(.4, 0, 1, 1)` | everything that leaves (and 30 % faster than entering) |
| `spring-pop` | stiffness 400, damping 28 | number pop-in, badges |
| `stagger` | 40 ms per item, max 10 items | lists, KPI grid |

### 7.2 Page transitions

- **Between sidebar pages:** `AnimatePresence mode="wait"`.
  - Out: fade to 0 + 8-px rise, 200 ms `ease-in`.
  - In: fade from 0 + 12-px rise, 300 ms `ease-out`.
  - The map container is **shared and persistent**: it never unmounts. Only the cards and panels transition, and the camera eases to the page's default view.
- **From the RankList or the map to Ma commune:** **Page slide** (transitions.dev, « Page side-by-side »): the new view slides in from the right, the old one moves 30 % left and fades. Going back reverses it.

### 7.3 The Accueil splash screen

**Name and logo.** The site is called **Tizi**. In Amazigh, a *tizi* is the pass between two mountains, where people cross. The mark (`web/public/favicon.svg`, `components/TiziLogo.tsx`) is a teal tile with two peaks:
- the low, light coast, with a signal over it;
- the high, dark Rif;
- the pass between them.

Tagline: « La carte de la fracture numérique au nord du Maroc ». The sidebar shows the mark with the name under it.

**Inspiration:** the logo-plus-name lockup reveal of Dribbble « Logo Animation on Splash Screen » (shots/25193732), re-made with our mark.

About 4 s in total. It plays **once per session** (`sessionStorage`). « Passer », any click or any key skips it. With reduced motion it does not play.

| t | What happens |
|---|---|
| 0.0 s | Full-screen `--bg`. The teal tile pops in (spring) |
| 0.3 s | The coast peak rises into the tile, then the Rif peak (0.45 s) |
| 0.75 s | The pass is cut between the two peaks (line drawn) |
| 0.95 s | The signal appears over the coast: dot, then the two arcs |
| 1.45 s | « Tizi » slides out from behind the tile; the tile moves left as the name's box grows |
| 2.0 s | The tagline rises under the lockup |
| 2.6 s | The splash fades (600 ms). Behind it the communes fill from the coast to the Rif, ordered by IVNC |
| 3.3 s | The camera flies from the coast to the whole region |
| 4.4 s | The cards and KPIs appear (KPIs count up with **Number pop-in**) |

### 7.4 Transitions used, element by element

All from transitions.dev, free tier. The snippets are adapted to our tokens; the source names are kept in a comment for credit.

| Element | Transition (transitions.dev) | Duration / easing | Trigger |
|---|---|---|---|
| Intro title, page titles | **Texts reveal** | 400 ms, stagger 80 ms | mount |
| KPI numbers (Accueil) | **Number pop-in** (digits on a 3D drum with a bounce) | `spring-pop` | first mount only |
| Big intro counters | **Spinning counter** | 900 ms `ease-out` | intro step 3.0 s |
| Simulator big number and gain | **Number subtle change** | 250 ms, from the **previous value**, never from 0 | N / T / priority change |
| Map and data loading | **Skeleton loader and reveal** (pulse → content cross-fade) | pulse 1.2 s; reveal 250 ms | until data ready |
| Map hover tooltip | **Tooltip open/close** (delayed in, travels, instant out) | in 120 ms after 80-ms delay; out 0 ms | hover commune or site |
| CommuneCard | **Panel reveal** (desktop, floating card) / **Modal open/close** (mobile) | 400 ms `ease-out`, scale 0.96 → 1 | map click; Esc / ✕ closes |
| TypeCard expand | **Card resize** | 400 ms `ease-out` | click |
| T pills, priority toggle, page tabs | **Tabs sliding** (pill indicator follows the active tab) | 250 ms spring | click / keyboard |
| N slider | **Magnetic slider** (thumb snaps to ticks 5/10/20/30) | 150 ms | drag |
| « Comment c'est calculé ? » drawer | **Panel reveal** | 400 ms | click |
| Méthode sections | **Accordion** (grid-rows height + chevron morph) | 300 ms | click |
| Export / share feedback | **Toast open/close** (rises with fade, blur and scale) | in 250 ms, auto-hide 3 s | after export / copy |
| « Voir la fiche → », « Explorer » | **Learn more hover** (chevron shifts on hover) | 150 ms | hover |
| TypeCards (Profils) | **3D tilt**, subtle: max 4°, no glare | 150 ms | pointer move |
| Sidebar icon change | **Icon swap** (scale and blur) | 150 ms | page change |

### 7.5 Not used

- **AI-chat transitions:** Reasoning stream, Thinking states, Streaming text, Matrix dot loader, Shimmer text.
- **Playful effects:** Like button, Confetti burst, Avatar group hover, Error state shake, Input clear with dissolve.
- **App-specific:** To-do reorder, Drag & drop, Notification badge, Gooey plus menu, Banner stacking.
- **Every Pro item.**

They suit apps and chatbots, not a public-data dashboard.

### 7.6 Rules

1. **`prefers-reduced-motion: reduce`:** no intro (the final state shows directly), no camera flights (jump), no counters (final value), no tilt. Fades shorter than 150 ms may stay.
2. **Animate `transform` and `opacity` only.** No `filter: blur` on large surfaces over the map (it drops frames on WebGL).
3. **Animations play on mount, never on a filter change.** Changing a province or N updates content in place; only the changed number uses « Number subtle change ».
4. **No animation longer than 700 ms** outside the intro. Nothing blocks input: every animation can be interrupted.
5. **60 fps target** on a mid-range laptop. If the map drops frames, disable terrain first (2D toggle), not the UI motion.

---

## 8. Accessibility and quality

- **Keyboard:** every control is reachable by Tab, with a visible focus ring (2 px `--accent`, 2-px offset). Map: arrows pan, +/− zoom, Enter on a focused list row opens its commune.
- **Map fallback:** « Voir en tableau » under each map shows the same data as a sortable table.
- **Colour:** never the only signal; badges and legends carry text. The vulnerability scale stays readable in grayscale (monotone lightness).
- **Language and text:** `<html lang="fr">`; alt text on every chart image; ARIA labels on icon buttons.
- **Targets:** Lighthouse ≥ 90 for Performance and Accessibility on the Accueil and Simulateur pages; no layout shift on data load (skeletons have the final size).

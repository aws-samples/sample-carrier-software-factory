# Factory Costs

> Category: Professional & Corporate
> A calm operational dashboard for the Kiro credits a Kiro Crew software factory spends. One focal burn signal in orange, everything else in ink, paper and teal, with numbers you can scan at a glance in light and dark.

## 1. Visual theme and atmosphere

The dashboard answers one question first: what did the factory spend today, and is that within budget? Everything else (tiers, models, issues, waste) is supporting evidence. So the page has one loud element and many quiet ones.

- **Mood:** operational and calm. It reads like a status console, not a marketing page. No gradients, glass or decorative illustration.
- **Host:** the page lives inside the Kiro Crew web UI. It inherits the host's surfaces, text colours, fonts (Space Grotesk, JetBrains Mono) and radii (6 / 8 / 12 px) and must look native in any of the host's light and dark themes. The brand owns only data colour: the focal accent and the chart palette.
- **Brand anchors:** the house palette, these values are its source: ink `#232F3E`, accent `#ED7100`, muted `#5F6B7A`, paper `#E9EDF2`, link `#00777A`, soft `#9AA7B4`, accent dark `#9A4A00`, accent tint `#FEF4EB`, link tint `#E6F2F2`.

## 2. Color

### Roles (light / dark)

| Role | Token | Light | Dark | Use |
|---|---|---|---|---|
| Page | `--bg` | `#F2F4F7` | `#111821` | page background |
| Panel | `--surface` | `#FFFFFF` | `#18212C` | cards, tiles, chart surface |
| Paper | `--surface-warm` | `#E9EDF2` | `#1F2935` | table header cells, notes |
| Ink | `--fg` | `#232F3E` | `#E6EBF0` | values, headings |
| Body | `--fg-2` | `#3A4656` | `#C5CDD6` | body text, labels |
| Muted | `--muted`, `--meta` | `#5F6B7A` | `#9AA7B4` | captions, axis labels, table heads |
| Border | `--border` / `--border-soft` | `#D5DCE4` / `#E9EDF2` | `#2C3746` / `#222C38` | card edge / row separator |
| Focal accent | `--accent` | `#ED7100` | `#F08A24` | today's spend, the burn line, the budget meter, primary action |
| Text on accent | `--accent-on` | `#1B2532` | `#111821` | label on an orange button |
| Accent as text | `--accent-text` | `#9A4A00` | `#FFB46B` | "hot" chip text |
| Success | `--success` | `#00777A` | `#3CC4C7` | within budget, merged, connected |
| Warning | `--warn` | `#8A5A00` | `#E5B455` | partial data, unmetered turns, near budget |
| Danger | `--danger` | `#B42318` | `#F2837A` | over budget, failed turns, refresh failed |

The accent stays in its lane: at most two visible uses per screen (the burn panel edge plus its meter, or the burn line). It is never used for a category in a chart and never for body text (`#ED7100` on white is 3.0:1).

### Chip tints (C-extension family `--tag-bg-*`)

`--tag-bg-hot` `#FEF4EB`, `--tag-bg-ok` `#E6F2F2`, `--tag-bg-dim` `#E9EDF2`, `--tag-bg-warn` `#FDF3DC`, `--tag-bg-danger` `#FDECEA`. Dark mode uses 14-16% alpha of the dark status colour over `--surface`.

### Chart palette (C-extensions `--chart-*`)

Categorical slots in a fixed order, never cycled. A seventh series folds into **Other** (`--chart-other`, the house "soft" grey). Single-series charts (ranked bars, tier bars) use slot 1 only; the burn line uses the focal accent.

| Slot | Light | Dark |
|---|---|---|
| 1 teal | `#008F96` | `#109499` |
| 2 orange | `#ED7100` | `#DB6A10` |
| 3 indigo | `#5A62C8` | `#6E74DC` |
| 4 olive | `#8C8C00` | `#8E8E12` |
| 5 magenta | `#C24F8A` | `#C95A94` |
| 6 violet | `#7A5FD0` | `#8A72E0` |
| Other | `#9AA7B4` | `#5F6B7A` |

Validated with the dataviz palette validator (OKLCH lightness band, chroma floor, adjacent-pair CVD separation, normal-vision floor, 3:1 against the chart surface):

- light on `#FFFFFF`: all checks pass; worst adjacent CVD delta E 11.8, normal-vision 16.6;
- dark on `#18212C`: all checks pass; worst adjacent CVD 12.0, normal-vision 15.6;
- slots 1-3 also pass with all pairs compared (scatter, small multiples) in both modes; past three series, use direct labels or fold to Other.

Chart text never wears a series colour: values and labels stay in ink or muted.

### Text contrast (WCAG 2.x, checked by `scripts/build.mjs`)

| Pair | Light | Dark |
|---|---|---|
| ink on panel | 13.57 | 13.54 |
| muted on panel / page / paper | 5.43 / 4.92 / 4.61 | 6.62 / 7.28 / 6.00 |
| success / warn / danger on panel | 5.36 / 5.93 / 6.57 | 7.67 / 8.50 / 6.42 |
| chip text on its tint (ok / warn / danger / hot) | 4.68 / 5.37 / 5.75 / 5.77 | on translucent tints over panel |
| text on accent | 5.13 | 7.11 |

## 3. Typography

- **Families:** `--font-display` and `--font-body` Space Grotesk (the Kiro Crew sans), `--font-mono` JetBrains Mono. Inside Kiro Crew the host font stack wins; do not ship font files.
- **Scale:** 12 / 13 / 14 / 16 / 20 / 24 / 32 / 40 px (`--text-xs` ... `--text-4xl`). 12 px is the floor: no 10-11 px text anywhere, axis labels included.
- **Numbers:** every number uses `font-variant-numeric: tabular-nums` and is right-aligned in tables. Money shows two decimals under $1,000; credits show one decimal under 100.
- **Hierarchy:** the burn value is the only 40 px number. KPI tile values are 22 px. Panel titles are 14 px semibold; labels and table heads are 12 px uppercase with 0.04 em tracking, in muted.

## 4. Spacing and grid

- 4 px base grid (`--space-1` ... `--space-12`). Panels pad 16 x 20 px; tiles 12 x 16 px; 16 px between panels.
- Page: full width of the Kiro Crew content area (max 1440 px), 24 px gutters.
- Grid: hero row = burn panel (300-380 px) + burn chart (rest); KPI row = auto-fit tiles of at least 170 px; two-up rows of at least 420 px; everything stacks to one column below 960 px.

## 5. Layout and composition

First screen, top to bottom:

1. **Page header** (host `PageHeader`): title, one-line subtitle; actions on the right: window segmented control (Today / Yesterday / 7 days / 30 days; #647: Today is since local midnight, Yesterday the calendar day before), Refresh, Settings.
2. **Coverage strip:** status chips for GitLab (connected / partial / not configured), unmetered turns, share attributed to an issue, and "Updated hh:mm".
3. **Banners**, only when needed: refresh failed (danger, keeps the last data on screen), GitLab partial (warning).
4. **Hero row:** the burn panel, one component in every window (#647): the window's spend as its large number and title, the daily budget's meter and row (today's spend; yesterday's in Yesterday), the last-hour rate and, in Today, when the budget runs out; and the burn chart (Today: cumulative spend hour by hour since local midnight; Yesterday: over its 24 hours; daily bars for 7 and 30 day windows).
5. **KPI tiles:** cost per merged MR, wasted, issues worked, agent time, human interventions.
6. **Two-up:** cost per task by tier (median per issue, tick at the most expensive) and where the credits go (ranked bars by model / stage / agent / source).
7. **Cost per issue** table, sortable, runaway rows tinted.
8. **Two-up diagnostics:** time by stage (running vs waiting) and failed or cut-off turns.
9. **Coverage list:** how the numbers are made (sources, rate, time zone).

## 6. Components

All component recipes are in `components.html`; the dashboard implements them in `ui/src/styles.css` with an `fc-` prefix.

- **Burn panel** (`.panel-burn`): a panel with a 4 px accent edge on the left, the 40 px value, a credits sub-line, an 8 px budget meter (accent fill; danger fill over budget), a two-sided meter legend ("63% of $8.00" / "$2.96 left") and a facts list. With no budget it shows a "Set a budget" button instead of the meter.
- **Burn-rate chart:** single series, 2 px accent line, 4 px end dot ringed with the surface colour, dashed muted budget line labelled at the right end, dotted pace extension, five recessive grid lines, `$` ticks with adaptive decimals. Hover shows a crosshair and a tooltip with the hour's spend and the running total. A visually hidden table carries the same data.
- **KPI tile** (`.tile`): label (12 px uppercase muted), value (22 px ink), one sub-line that explains the value. No colour in tiles.
- **Ranked bars** (`.bars`): label, a 14 px track with a teal fill (Other in grey), value plus share. Sorted descending, top 8, the rest folded into Other with its count.
- **Status chip** (`.chip`): pill with a 6 px dot and a label; tones ok, hot, warn, danger, dim. Never colour alone.
- **Tier tag** (`.tier`): T1-T4 in mono inside a 1 px border.
- **Table:** paper header row, 12 px uppercase heads, 1 px soft row separators, right-aligned tabular numbers, the sorted column marked with ↓, runaway rows tinted with `--tag-bg-hot`, the "no issue" row last and muted.
- **Segmented control** (`.seg`): buttons with `aria-pressed`; the pressed one gets the accent tint and ink text.
- **Buttons:** neutral by default; the primary button (Save) is the only filled accent button.
- **States:** loading skeletons at the final layout's heights (no jumps), an empty panel with one action ("Show 7 days"), warning and danger banners with a bold first clause.
- **Settings field:** label above, input with a 1 px border, a hint line below; numeric fields are `type="number"` and marked `aria-invalid` when out of range.

### Inside Kiro Crew (host bridge)

| Design-system role | In the app | Source |
|---|---|---|
| `--bg`, `--surface`, `--fg`, `--fg-2`, `--muted`, `--border` | `--fc-bg`, `--fc-surface`, `--fc-fg`, `--fc-fg-2`, `--fc-muted`, `--fc-border` | host `--bg`, `--card`, `--text-strong`, `--text`, `--muted`, `--border`, falling back to the values above |
| primary action, pressed state, focus ring | `--fc-action`, `--fc-action-subtle`, `--fc-ring` | host `--accent`, `--accent-subtle`, `--ring` (Kiro Crew's own interaction colour) |
| `--accent`, status, chips, `--chart-*` | `--fc-accent`, `--fc-success` ..., `--fc-chart-*` | this design system; light or dark steps chosen from the host theme's `color-scheme` |

So the chrome feels native to whatever theme the participant picked, and the data keeps one consistent, validated colour language.

### Two page themes

This design system is the **Factory** theme of the page. Every other choice applies `design-systems/kiro-crew` (the Kiro Crew design language, reverse-engineered with provenance) to the same components: the theme accent for the burn panel edge, the burn line, the meter and chart slot 1; theme washes for chips (pill, mono, no dot); sentence-case table heads; raised-pill segments. The palette is one of the 19 built-in Kiro Crew themes: **Kiro Crew theme** (the default) follows whatever the user picked in Kiro Crew, or any of the 19 can be pinned (Kiro, Dracula, Nord, Gruvbox ...; `design-systems/kiro-crew/themes/`). A Kiro Crew theme pack the catalog does not know falls back to the host variables with Kiro values behind them. The picker in Settings shows a swatch per theme; the choice applies at once and is stored per browser (`localStorage["factory-costs:theme"]`: `host`, `factory` or a palette slug). Both themes follow the host light or dark mode, read from `html[data-mode]` (Kiro Crew's resolved polarity) with `color-scheme` as the fallback. In `ui/src/styles.css` the Factory values are the base `.fc` block and the Kiro theme is `.fc[data-fc-theme="kiro"]`.

## 7. Motion and interaction

- 120 ms (`--motion-fast`) for hover and pressed states, 200 ms (`--motion-base`) for state changes, `cubic-bezier(0.2, 0, 0, 1)`.
- No entrance animations; the 60 s auto-refresh replaces numbers in place. Skeletons shimmer only while loading and stop under `prefers-reduced-motion`.
- Focus is a 2 px ring in the host ring colour (3 px accent glow in the standalone fixture). Every interactive element is a real `button`, `a` or `input`.

## 8. Voice and brand

- Literal labels: "Spent today", "Where the credits go", "Cost per merged MR". No jargon a tech lead would have to decode; tier tags carry their meaning ("T1 small fix").
- Honest about uncertainty: unmetered turns are "not metered", never "free"; partial GitLab data says what is missing.
- Numbers first, then the explanation in a sub-line.

## 9. Anti-patterns

- Status colours (success, warn, danger) used as chart categories.
- Cycling the chart palette past slot 6, or colouring a series by its rank so a filter repaints it.
- Two y-axes; a pie for more than three parts.
- Orange anywhere except the focal burn signal and the primary button.
- Text under 12 px, or muted text on paper below 4.5:1.
- Hard-coded hex values in components (use the tokens), or hard-coded light colours that break the host's dark themes.
- A blank page while loading, or zeros where the data is unknown.

# Factory Costs design system: usage

An Open Design (`od-design-system-project/v1`) package for the Factory Costs dashboard. Authored by hand in this repo; the dashboard in `../ui/src` implements it.

## Read order (agents and reviewers)

1. This file.
2. `DESIGN.md`: intent, roles, the host bridge, component recipes, anti-patterns.
3. `tokens.css`: paste both blocks (`:root` and `:root[data-theme="dark"]`) into the first `<style>` of an artifact before any component CSS.
4. `components.manifest.json` for the component inventory; `components.html` when exact selectors or states matter.
5. `preview/`: `colors.html` (roles, with a dark toggle) and dashboard screenshots rendered from fixture data.

## Files

| File | What it is | Edited by |
|---|---|---|
| `manifest.json` | package entry, `id` = `factory-costs` | hand |
| `DESIGN.md` | design prose | hand |
| `tokens.css` | the token source of truth: all 56 schema tokens plus C-extensions | hand |
| `components.html` | fixture: burn panel, burn chart, KPI tile, ranked bars, table, chips, loading / empty / error, field | hand, except the token block |
| `design-tokens.json`, `tailwind-v4.css`, `components.manifest.json` | derived | `scripts/build.mjs` |
| `preview/*.png` | before/after screenshots | `../dev/shoot.py` |

C-extensions (outside the shared schema): `--accent-text`, `--chart-1` ... `--chart-6`, `--chart-other`, `--chart-grid`, `--chart-axis`, and the schema-allowed `--tag-bg-*` family.

## Rebuild and check

```bash
cd apps/factory-costs/design-system
node scripts/build.mjs          # rewrites the derived files, pastes tokens into components.html
node scripts/build.mjs --check  # CI-style: fails if anything is stale or off-contract
```

The script loads the contract from the installed Open Design app (read-only; override with `OD_RESOURCES=<.../Contents/Resources>`), and checks: every `TOKEN_SCHEMA` token declared, no undocumented extra tokens, WCAG AA for text and status pairs in light and dark, no undeclared tokens in `components.html`, and `manifest.json` against `validateDesignSystemProjectManifest`. Needs Node 22.6+ (it imports the schema's `.ts` file directly).

Screenshots (fixture data, headless Chrome, not your open browser):

```bash
cd apps/factory-costs
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name kiro --fc-theme kiro       # Kiro palette
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name factory --fc-theme factory
PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name before --rev 9c6dbdd
```

## Import into Open Design (desktop app 0.24.x)

Open Design lists a user design system from a folder in its data directory, and it only reads `manifest.json` when the folder name equals the manifest `id` (`factory-costs`). This folder is named `design-system`, so link or copy it under the right name. Do not change anything inside the app bundle.

**Option A: symlink (stays in sync with the repo).** With the repo checked out at `$REPO`:

```bash
OD_DATA="$HOME/Library/Application Support/Open Design/namespaces/release-stable/data"
ln -s "$REPO/apps/factory-costs/design-system" "$OD_DATA/design-systems/factory-costs"
```

Reopen the design-system picker (or restart Open Design); "Factory Costs" appears under Professional & Corporate. Remove it with `rm "$OD_DATA/design-systems/factory-costs"` (removes the link only).

**Option B: a copy through the daemon's install endpoint.** Copy the folder to a directory named `factory-costs`, then ask the running daemon to install it (it symlinks the folder into its data directory under its folder name):

```bash
cp -R "$REPO/apps/factory-costs/design-system" /tmp/factory-costs
curl -sS -X POST "<daemon-url>/api/design-systems/install" -H 'Content-Type: application/json' \
  -d '{"source":"local","path":"/tmp/factory-costs"}'
```

`<daemon-url>` is the local address the Open Design daemon listens on (the `od` CLI's `--daemon-url`).

**Do not use "Import local project"** (`od design-systems import-local`) for this folder: that path scans a codebase and regenerates DESIGN.md, tokens and components from what it finds, so it would replace this package with an auto-derived one.

## Do

- Keep schema token names exactly; derive new values in `tokens.css` and rebuild.
- Use `--accent` for the single focal element and the primary action only.
- Use chart slots in order; fold the seventh series into Other.
- Inside Kiro Crew, take surfaces, text and interaction colour from the host theme (see "Inside Kiro Crew" in DESIGN.md).

## Avoid

- Raw hex values outside the token blocks.
- Editing `design-tokens.json`, `tailwind-v4.css` or `components.manifest.json` by hand.
- Status colours as categories; text below 12 px.

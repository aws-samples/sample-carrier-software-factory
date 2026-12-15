# Third-party licences

What this repository includes, installs or runs that is not its own, with the version or range
it names, the licence and the source. The repository itself is under Apache-2.0 (`LICENSE`);
the parts derived from Kiro Crew are named in `NOTICE`.

## Kiro Crew

| Component | Version | Licence | Source | Use |
|---|---|---|---|---|
| Kiro Crew (core) | the release in `apps/issue-radar-ee/CORE` | Apache-2.0 | https://github.com/kirodotdev/KiroCrew | the gateway the apps run in; not included, installed by Kiro Crew's own installer |
| Kiro Crew's Issue Radar | upstream commit in `apps/issue-radar-ee/UPSTREAM` | Apache-2.0 | https://github.com/kirodotdev/KiroCrew | `apps/issue-radar-ee` is derived from it (`NOTICE`) |

## Python packages

From `apps/issue-radar-ee/pyproject.toml` and `requirements-dev.txt`. The exact versions each
project resolves are in `apps/issue-radar-ee/uv.lock` and `carrier/uv.lock` (#625).

| Package | Version | Licence | Source | Use |
|---|---|---|---|---|
| PyYAML | `>=6,<7` (`pyproject.toml`), `>=6` (`requirements-dev.txt`) | MIT | https://pypi.org/project/PyYAML/ | read by the app and the scripts; in every stock Kiro Crew core |
| PyJWT[crypto] | `==2.15.0` | MIT | https://pypi.org/project/PyJWT/ | GitHub App credentials (extra `github-app`) |
| cryptography | the one of the Kiro Crew core | Apache-2.0 OR BSD-3-Clause | https://pypi.org/project/cryptography/ | needed by PyJWT[crypto]; in every stock core, not vendored |
| boto3 | `>=1.34,<2` | Apache-2.0 | https://pypi.org/project/boto3/ | optional: AWS Secrets Manager credentials (extra `aws`); not in the bundle |
| setuptools | `>=77` | MIT | https://pypi.org/project/setuptools/ | builds the app's package (`build-system`) |
| pytest | `>=8` | MIT | https://pypi.org/project/pytest/ | tests only |
| aiohttp | `>=3.9` | Apache-2.0 | https://pypi.org/project/aiohttp/ | tests only (the app uses the core's own copy) |
| pytest-xdist | `==3.8.0` (`factory/requirements-ci.txt`) | MIT | https://pypi.org/project/pytest-xdist/ | tests only, in CI |

**What the release bundle vendors** (`apps/issue-radar-ee/tools/build-release.sh`, `vendor/`):
the app itself and PyJWT `2.15.0` (MIT), hash-checked from
`apps/issue-radar-ee/tools/release-requirements.txt`. PyYAML and cryptography are not vendored:
they come with the core.

## npm packages of `apps/factory-costs/ui`

The top level of `package.json` is `react` and `react-dom` (dependencies) and `vite` and
`@vitejs/plugin-react` (devDependencies). Below is every package of `package-lock.json`, as the
lock names it. "Build only" packages build the page and are not in it.

`@kirocrew/app-sdk` and `lucide-react` (ISC, https://lucide.dev) are not installed here: the
Kiro Crew host gives them to the page at runtime (`apps/factory-costs/ui/.npmrc`).

The built page, `apps/factory-costs/ui/dist/index.mjs`, holds no npm package: `react` and `react-dom`
are external too (`apps/factory-costs/ui/vite.config.ts`). The build says so in
`dist/THIRD-PARTY-NOTICES.txt`, and `tests/test_bundle.py` checks that every package it
names is in this table at the version of `package-lock.json` (#624).

| Package | Version | Licence | Use |
|---|---|---|---|
| `@babel/code-frame` | 7.29.7 | MIT | build only |
| `@babel/compat-data` | 7.29.7 | MIT | build only |
| `@babel/core` | 7.29.7 | MIT | build only |
| `@babel/generator` | 7.29.8 | MIT | build only |
| `@babel/helper-compilation-targets` | 7.29.7 | MIT | build only |
| `@babel/helper-globals` | 7.29.7 | MIT | build only |
| `@babel/helper-module-imports` | 7.29.7 | MIT | build only |
| `@babel/helper-module-transforms` | 7.29.7 | MIT | build only |
| `@babel/helper-plugin-utils` | 7.29.7 | MIT | build only |
| `@babel/helper-string-parser` | 7.29.7 | MIT | build only |
| `@babel/helper-validator-identifier` | 7.29.7 | MIT | build only |
| `@babel/helper-validator-option` | 7.29.7 | MIT | build only |
| `@babel/helpers` | 7.29.10 | MIT | build only |
| `@babel/parser` | 7.29.9 | MIT | build only |
| `@babel/plugin-transform-react-jsx-self` | 7.29.7 | MIT | build only |
| `@babel/plugin-transform-react-jsx-source` | 7.29.7 | MIT | build only |
| `@babel/template` | 7.29.7 | MIT | build only |
| `@babel/traverse` | 7.29.10 | MIT | build only |
| `@babel/types` | 7.29.8 | MIT | build only |
| `@esbuild/aix-ppc64` | 0.25.12 | MIT | build only |
| `@esbuild/android-arm` | 0.25.12 | MIT | build only |
| `@esbuild/android-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/android-x64` | 0.25.12 | MIT | build only |
| `@esbuild/darwin-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/darwin-x64` | 0.25.12 | MIT | build only |
| `@esbuild/freebsd-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/freebsd-x64` | 0.25.12 | MIT | build only |
| `@esbuild/linux-arm` | 0.25.12 | MIT | build only |
| `@esbuild/linux-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/linux-ia32` | 0.25.12 | MIT | build only |
| `@esbuild/linux-loong64` | 0.25.12 | MIT | build only |
| `@esbuild/linux-mips64el` | 0.25.12 | MIT | build only |
| `@esbuild/linux-ppc64` | 0.25.12 | MIT | build only |
| `@esbuild/linux-riscv64` | 0.25.12 | MIT | build only |
| `@esbuild/linux-s390x` | 0.25.12 | MIT | build only |
| `@esbuild/linux-x64` | 0.25.12 | MIT | build only |
| `@esbuild/netbsd-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/netbsd-x64` | 0.25.12 | MIT | build only |
| `@esbuild/openbsd-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/openbsd-x64` | 0.25.12 | MIT | build only |
| `@esbuild/openharmony-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/sunos-x64` | 0.25.12 | MIT | build only |
| `@esbuild/win32-arm64` | 0.25.12 | MIT | build only |
| `@esbuild/win32-ia32` | 0.25.12 | MIT | build only |
| `@esbuild/win32-x64` | 0.25.12 | MIT | build only |
| `@jridgewell/gen-mapping` | 0.3.13 | MIT | build only |
| `@jridgewell/remapping` | 2.3.5 | MIT | build only |
| `@jridgewell/resolve-uri` | 3.1.2 | MIT | build only |
| `@jridgewell/sourcemap-codec` | 1.6.0 | MIT | build only |
| `@jridgewell/trace-mapping` | 0.3.31 | MIT | build only |
| `@napi-rs/lzma-linux-x64-gnu` | 1.5.1 | MIT | build only |
| `@rolldown/pluginutils` | 1.0.0-beta.27 | MIT | build only |
| `@rollup/rollup-android-arm-eabi` | 4.64.6 | MIT | build only |
| `@rollup/rollup-android-arm64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-darwin-arm64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-darwin-x64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-freebsd-arm64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-freebsd-x64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-arm-gnueabihf` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-arm-musleabihf` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-arm64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-arm64-musl` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-loong64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-loong64-musl` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-ppc64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-ppc64-musl` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-riscv64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-riscv64-musl` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-s390x-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-x64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-linux-x64-musl` | 4.64.6 | MIT | build only |
| `@rollup/rollup-openbsd-x64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-openharmony-arm64` | 4.64.6 | MIT | build only |
| `@rollup/rollup-win32-arm64-msvc` | 4.64.6 | MIT | build only |
| `@rollup/rollup-win32-ia32-msvc` | 4.64.6 | MIT | build only |
| `@rollup/rollup-win32-x64-gnu` | 4.64.6 | MIT | build only |
| `@rollup/rollup-win32-x64-msvc` | 4.64.6 | MIT | build only |
| `@types/babel__core` | 7.20.5 | MIT | build only |
| `@types/babel__generator` | 7.27.0 | MIT | build only |
| `@types/babel__template` | 7.4.4 | MIT | build only |
| `@types/babel__traverse` | 7.28.0 | MIT | build only |
| `@types/estree` | 1.0.9 | MIT | build only |
| `@vitejs/plugin-react` | 4.7.0 | MIT | build only |
| `baseline-browser-mapping` | 2.11.28 | Apache-2.0 | build only |
| `browserslist` | 4.29.3 | MIT | build only |
| `caniuse-lite` | 1.0.30001816 | CC-BY-4.0 | build only |
| `convert-source-map` | 2.0.0 | MIT | build only |
| `debug` | 4.4.3 | MIT | build only |
| `electron-to-chromium` | 1.5.454 | ISC | build only |
| `esbuild` | 0.25.12 | MIT | build only |
| `escalade` | 3.2.0 | MIT | build only |
| `fdir` | 6.5.0 | MIT | build only |
| `fsevents` | 2.3.3 | MIT | build only |
| `gensync` | 1.0.0-beta.2 | MIT | build only |
| `js-tokens` | 4.0.0 | MIT | dependency; the host gives it at runtime, not in the built page |
| `jsesc` | 3.1.0 | MIT | build only |
| `json5` | 2.2.3 | MIT | build only |
| `loose-envify` | 1.4.0 | MIT | dependency; the host gives it at runtime, not in the built page |
| `lru-cache` | 5.1.1 | ISC | build only |
| `ms` | 2.1.3 | MIT | build only |
| `nanoid` | 3.3.20 | MIT | build only |
| `node-releases` | 2.0.58 | MIT | build only |
| `picocolors` | 1.1.1 | ISC | build only |
| `picomatch` | 4.0.7 | MIT | build only |
| `postcss` | 8.5.30 | MIT | build only |
| `react` | 18.3.1 | MIT | dependency; the host gives it at runtime, not in the built page |
| `react-dom` | 18.3.1 | MIT | dependency; the host gives it at runtime, not in the built page |
| `react-refresh` | 0.17.0 | MIT | build only |
| `rollup` | 4.64.6 | MIT | build only |
| `scheduler` | 0.23.2 | MIT | dependency; the host gives it at runtime, not in the built page |
| `semver` | 6.3.1 | ISC | build only |
| `source-map-js` | 1.2.2 | BSD-3-Clause | build only |
| `tinyglobby` | 0.2.17 | MIT | build only |
| `update-browserslist-db` | 1.3.4 | MIT | build only |
| `vite` | 6.4.6 | MIT | build only |
| `yallist` | 3.1.1 | ISC | build only |

## npm packages in the built UI of `apps/issue-radar-ee`

The committed built UI, `apps/issue-radar-ee/app/issue-radar-ee/ui/dist/`, is built inside the
`website/` folder of the Kiro Crew release in `apps/issue-radar-ee/CORE`, from that release's
`package-lock.json` (`apps/issue-radar-ee/tools/build-ui.sh`). Below is every npm package whose
code is in it (#624). The build writes the same list, with each package's licence text, into
`dist/THIRD-PARTY-NOTICES.txt` (`thirdPartyNotices` in `apps/issue-radar-ee/ui/vite.ee.config.ts`),
and `tests/test_bundle.py` fails when this table and that file differ. React, React Query,
lucide and the app SDK are not in it: the Kiro Crew host gives them to the page at runtime.

| Package | Version | Licence |
|---|---|---|
| `@braintree/sanitize-url` | 7.1.2 | MIT |
| `@floating-ui/core` | 1.8.0 | MIT |
| `@floating-ui/dom` | 1.8.0 | MIT |
| `@floating-ui/react-dom` | 2.1.9 | MIT |
| `@floating-ui/utils` | 0.2.12 | MIT |
| `@iconify/utils` | 3.1.3 | MIT |
| `@mermaid-js/parser` | 1.2.0 | MIT |
| `@pierre/diffs` | 1.3.5 | apache-2.0 |
| `@pierre/theme` | 2.0.0 | apache-2.0 |
| `@pierre/theming` | 1.0.1 | apache-2.0 |
| `@radix-ui/number` | 1.1.3 | MIT |
| `@radix-ui/primitive` | 1.1.4 | MIT |
| `@radix-ui/primitive` | 1.1.7 | MIT |
| `@radix-ui/react-arrow` | 1.1.10 | MIT |
| `@radix-ui/react-collection` | 1.1.10 | MIT |
| `@radix-ui/react-collection` | 1.1.15 | MIT |
| `@radix-ui/react-compose-refs` | 1.1.3 | MIT |
| `@radix-ui/react-compose-refs` | 1.1.5 | MIT |
| `@radix-ui/react-context` | 1.1.4 | MIT |
| `@radix-ui/react-context` | 1.2.2 | MIT |
| `@radix-ui/react-context-menu` | 2.3.1 | MIT |
| `@radix-ui/react-dialog` | 1.1.23 | MIT |
| `@radix-ui/react-direction` | 1.1.2 | MIT |
| `@radix-ui/react-direction` | 1.1.4 | MIT |
| `@radix-ui/react-dismissable-layer` | 1.1.13 | MIT |
| `@radix-ui/react-dismissable-layer` | 1.1.19 | MIT |
| `@radix-ui/react-dropdown-menu` | 2.1.18 | MIT |
| `@radix-ui/react-focus-guards` | 1.1.4 | MIT |
| `@radix-ui/react-focus-guards` | 1.1.6 | MIT |
| `@radix-ui/react-focus-scope` | 1.1.10 | MIT |
| `@radix-ui/react-focus-scope` | 1.1.16 | MIT |
| `@radix-ui/react-id` | 1.1.2 | MIT |
| `@radix-ui/react-id` | 1.1.4 | MIT |
| `@radix-ui/react-menu` | 2.1.18 | MIT |
| `@radix-ui/react-popover` | 1.1.23 | MIT |
| `@radix-ui/react-popper` | 1.3.1 | MIT |
| `@radix-ui/react-popper` | 1.3.7 | MIT |
| `@radix-ui/react-portal` | 1.1.12 | MIT |
| `@radix-ui/react-portal` | 1.1.17 | MIT |
| `@radix-ui/react-presence` | 1.1.10 | MIT |
| `@radix-ui/react-presence` | 1.1.6 | MIT |
| `@radix-ui/react-primitive` | 2.1.10 | MIT |
| `@radix-ui/react-primitive` | 2.1.6 | MIT |
| `@radix-ui/react-roving-focus` | 1.1.13 | MIT |
| `@radix-ui/react-roving-focus` | 1.1.19 | MIT |
| `@radix-ui/react-select` | 2.3.7 | MIT |
| `@radix-ui/react-slot` | 1.3.0 | MIT |
| `@radix-ui/react-slot` | 1.3.3 | MIT |
| `@radix-ui/react-tabs` | 1.1.21 | MIT |
| `@radix-ui/react-use-callback-ref` | 1.1.2 | MIT |
| `@radix-ui/react-use-callback-ref` | 1.1.4 | MIT |
| `@radix-ui/react-use-controllable-state` | 1.2.3 | MIT |
| `@radix-ui/react-use-controllable-state` | 1.2.6 | MIT |
| `@radix-ui/react-use-effect-event` | 0.0.5 | MIT |
| `@radix-ui/react-use-escape-keydown` | 1.1.2 | MIT |
| `@radix-ui/react-use-is-hydrated` | 0.1.3 | MIT |
| `@radix-ui/react-use-layout-effect` | 1.1.2 | MIT |
| `@radix-ui/react-use-layout-effect` | 1.1.4 | MIT |
| `@radix-ui/react-use-previous` | 1.1.4 | MIT |
| `@radix-ui/react-use-size` | 1.1.2 | MIT |
| `@radix-ui/react-use-size` | 1.1.4 | MIT |
| `@radix-ui/react-visually-hidden` | 1.2.11 | MIT |
| `@reduxjs/toolkit` | 2.12.0 | MIT |
| `@shikijs/core` | 4.4.2 | MIT |
| `@shikijs/engine-javascript` | 4.4.2 | MIT |
| `@shikijs/engine-oniguruma` | 4.4.2 | MIT |
| `@shikijs/langs` | 4.4.2 | MIT |
| `@shikijs/primitive` | 4.4.2 | MIT |
| `@shikijs/themes` | 4.4.2 | MIT |
| `@shikijs/transformers` | 4.4.2 | MIT |
| `@shikijs/types` | 4.4.2 | MIT |
| `@shikijs/vscode-textmate` | 10.0.2 | MIT |
| `@ungap/structured-clone` | 1.3.1 | ISC |
| `@upsetjs/venn.js` | 2.0.0 | MIT |
| `aria-hidden` | 1.2.6 | MIT |
| `bail` | 2.0.2 | MIT |
| `ccount` | 2.0.1 | MIT |
| `character-entities-html4` | 2.1.0 | MIT |
| `character-entities-legacy` | 3.0.0 | MIT |
| `clsx` | 2.1.1 | MIT |
| `comma-separated-tokens` | 2.0.3 | MIT |
| `cose-base` | 1.0.3 | MIT |
| `cose-base` | 2.2.0 | MIT |
| `cytoscape` | 3.33.1 | MIT |
| `cytoscape-cose-bilkent` | 4.1.0 | MIT |
| `cytoscape-fcose` | 2.2.0 | MIT |
| `d3` | 7.9.0 | ISC |
| `d3-array` | 2.12.1 | BSD-3-Clause |
| `d3-array` | 3.2.4 | ISC |
| `d3-axis` | 3.0.0 | ISC |
| `d3-brush` | 3.0.0 | ISC |
| `d3-color` | 3.1.0 | ISC |
| `d3-dispatch` | 3.0.1 | ISC |
| `d3-ease` | 3.0.1 | BSD-3-Clause |
| `d3-format` | 3.1.2 | ISC |
| `d3-hierarchy` | 3.1.2 | ISC |
| `d3-interpolate` | 3.0.1 | ISC |
| `d3-path` | 1.0.9 | BSD-3-Clause |
| `d3-path` | 3.1.0 | ISC |
| `d3-sankey` | 0.12.3 | BSD-3-Clause |
| `d3-scale` | 4.0.2 | ISC |
| `d3-scale-chromatic` | 3.1.0 | ISC |
| `d3-selection` | 3.0.0 | ISC |
| `d3-shape` | 1.3.7 | BSD-3-Clause |
| `d3-shape` | 3.2.0 | ISC |
| `d3-time` | 3.1.0 | ISC |
| `d3-time-format` | 4.1.0 | ISC |
| `d3-timer` | 3.0.1 | ISC |
| `d3-transition` | 3.0.1 | ISC |
| `d3-zoom` | 3.0.0 | ISC |
| `dagre-d3-es` | 7.0.14 | MIT |
| `dayjs` | 1.11.21 | MIT |
| `decode-named-character-reference` | 1.3.0 | MIT |
| `devlop` | 1.1.0 | MIT |
| `diff` | 9.0.0 | BSD-3-Clause |
| `dompurify` | 3.4.17 | (MPL-2.0 OR Apache-2.0) |
| `entities` | 6.0.1 | BSD-2-Clause |
| `es-toolkit` | 1.50.0 | MIT |
| `escape-string-regexp` | 5.0.0 | MIT |
| `estree-util-is-identifier-name` | 3.0.0 | MIT |
| `extend` | 3.0.2 | MIT |
| `framer-motion` | 12.40.0 | MIT |
| `get-east-asian-width` | 1.6.0 | MIT |
| `get-nonce` | 1.0.1 | MIT |
| `hast-util-from-dom` | 5.0.1 | ISC |
| `hast-util-from-html-isomorphic` | 2.0.0 | MIT |
| `hast-util-from-parse5` | 8.0.3 | MIT |
| `hast-util-is-element` | 3.0.0 | MIT |
| `hast-util-parse-selector` | 4.0.0 | MIT |
| `hast-util-raw` | 9.1.0 | MIT |
| `hast-util-to-html` | 9.0.5 | MIT |
| `hast-util-to-jsx-runtime` | 2.3.6 | MIT |
| `hast-util-to-parse5` | 8.0.1 | MIT |
| `hast-util-to-text` | 4.0.2 | MIT |
| `hast-util-whitespace` | 3.0.0 | MIT |
| `hastscript` | 9.0.1 | MIT |
| `highlight.js` | 11.11.1 | BSD-3-Clause |
| `html-parse-stringify` | 4.0.1 | MIT |
| `html-to-image` | 1.11.13 | MIT |
| `html-url-attributes` | 3.0.1 | MIT |
| `html-void-elements` | 3.0.0 | MIT |
| `i18next` | 26.4.4 | MIT |
| `immer` | 11.1.8 | MIT |
| `inline-style-parser` | 0.2.7 | MIT |
| `internmap` | 2.0.3 | ISC |
| `is-plain-obj` | 4.1.0 | MIT |
| `katex` | 0.18.2 | MIT |
| `khroma` | 2.1.0 | MIT (licence file; `package.json` names none) |
| `layout-base` | 1.0.2 | MIT |
| `layout-base` | 2.0.1 | MIT |
| `lodash-es` | 4.18.1 | MIT |
| `longest-streak` | 3.1.0 | MIT |
| `lru_map` | 0.4.1 | MIT (`package.json`; the package has no licence file) |
| `markdown-table` | 3.0.4 | MIT |
| `marked` | 16.4.2 | MIT |
| `mdast-util-find-and-replace` | 3.0.2 | MIT |
| `mdast-util-from-markdown` | 2.0.3 | MIT |
| `mdast-util-gfm` | 3.1.0 | MIT |
| `mdast-util-gfm-autolink-literal` | 2.0.1 | MIT |
| `mdast-util-gfm-footnote` | 2.1.0 | MIT |
| `mdast-util-gfm-strikethrough` | 2.0.0 | MIT |
| `mdast-util-gfm-table` | 2.0.0 | MIT |
| `mdast-util-gfm-task-list-item` | 2.0.0 | MIT |
| `mdast-util-math` | 3.0.0 | MIT |
| `mdast-util-phrasing` | 4.1.0 | MIT |
| `mdast-util-to-hast` | 13.2.1 | MIT |
| `mdast-util-to-markdown` | 2.1.2 | MIT |
| `mdast-util-to-markdown-cjk-friendly` | 1.0.0 | MIT |
| `mdast-util-to-markdown-cjk-friendly-gfm-strikethrough` | 1.0.0 | MIT |
| `mdast-util-to-string` | 4.0.0 | MIT |
| `mermaid` | 11.16.1 | MIT |
| `micromark` | 4.0.2 | MIT |
| `micromark-core-commonmark` | 2.0.3 | MIT |
| `micromark-extension-cjk-friendly` | 2.0.1 | MIT |
| `micromark-extension-cjk-friendly-gfm-strikethrough` | 2.0.1 | MIT |
| `micromark-extension-cjk-friendly-util` | 3.0.1 | MIT |
| `micromark-extension-gfm` | 3.0.0 | MIT |
| `micromark-extension-gfm-autolink-literal` | 2.1.0 | MIT |
| `micromark-extension-gfm-footnote` | 2.1.0 | MIT |
| `micromark-extension-gfm-strikethrough` | 2.1.0 | MIT |
| `micromark-extension-gfm-table` | 2.1.1 | MIT |
| `micromark-extension-gfm-task-list-item` | 2.1.0 | MIT |
| `micromark-extension-math` | 3.1.0 | MIT |
| `micromark-factory-destination` | 2.0.1 | MIT |
| `micromark-factory-label` | 2.0.1 | MIT |
| `micromark-factory-space` | 2.0.1 | MIT |
| `micromark-factory-title` | 2.0.1 | MIT |
| `micromark-factory-whitespace` | 2.0.1 | MIT |
| `micromark-util-character` | 2.1.1 | MIT |
| `micromark-util-chunked` | 2.0.1 | MIT |
| `micromark-util-classify-character` | 2.0.1 | MIT |
| `micromark-util-combine-extensions` | 2.0.1 | MIT |
| `micromark-util-decode-numeric-character-reference` | 2.0.2 | MIT |
| `micromark-util-decode-string` | 2.0.1 | MIT |
| `micromark-util-html-tag-name` | 2.0.1 | MIT |
| `micromark-util-normalize-identifier` | 2.0.1 | MIT |
| `micromark-util-resolve-all` | 2.0.1 | MIT |
| `micromark-util-sanitize-uri` | 2.0.1 | MIT |
| `micromark-util-subtokenize` | 2.1.0 | MIT |
| `micromark-util-symbol` | 2.0.1 | MIT |
| `motion-dom` | 12.40.0 | MIT |
| `motion-utils` | 12.39.0 | MIT |
| `oniguruma-parser` | 0.12.2 | MIT |
| `oniguruma-to-es` | 4.3.6 | MIT |
| `parse5` | 7.3.0 | MIT |
| `property-information` | 7.2.0 | MIT |
| `react-i18next` | 17.0.11 | MIT |
| `react-markdown` | 10.1.0 | MIT |
| `react-remove-scroll` | 2.7.2 | MIT |
| `react-remove-scroll-bar` | 2.3.8 | MIT (`package.json`; the package has no licence file) |
| `react-style-singleton` | 2.2.3 | MIT |
| `react-virtuoso` | 4.18.3 | MIT |
| `redux` | 5.0.1 | MIT |
| `regex` | 6.1.0 | MIT |
| `regex-recursion` | 6.0.2 | MIT |
| `regex-utilities` | 2.3.0 | MIT |
| `rehype-katex` | 7.0.1 | MIT (`package.json`; the package has no licence file) |
| `rehype-raw` | 7.0.0 | MIT |
| `remark-cjk-friendly` | 2.3.1 | MIT |
| `remark-cjk-friendly-gfm-strikethrough` | 2.3.1 | MIT |
| `remark-gfm` | 4.0.1 | MIT |
| `remark-math` | 6.0.0 | MIT (`package.json`; the package has no licence file) |
| `remark-parse` | 11.0.0 | MIT |
| `remark-rehype` | 11.1.2 | MIT |
| `remark-stringify` | 11.0.0 | MIT |
| `roughjs` | 4.6.6 | MIT |
| `shiki` | 4.4.2 | MIT |
| `space-separated-tokens` | 2.0.2 | MIT |
| `stringify-entities` | 4.0.4 | MIT |
| `style-to-js` | 1.1.21 | MIT |
| `style-to-object` | 1.0.14 | MIT |
| `stylis` | 4.3.6 | MIT |
| `tailwind-merge` | 3.6.0 | MIT |
| `trim-lines` | 3.0.1 | MIT |
| `trough` | 2.2.0 | MIT |
| `ts-dedent` | 2.2.0 | MIT |
| `tslib` | 2.8.1 | 0BSD |
| `unified` | 11.0.5 | MIT |
| `unist-util-find-after` | 5.0.0 | MIT |
| `unist-util-is` | 6.0.1 | MIT |
| `unist-util-position` | 5.0.0 | MIT |
| `unist-util-stringify-position` | 4.0.0 | MIT |
| `unist-util-visit` | 5.1.0 | MIT |
| `unist-util-visit-parents` | 6.0.2 | MIT |
| `use-callback-ref` | 1.3.3 | MIT |
| `use-sidecar` | 1.1.3 | MIT |
| `use-sync-external-store` | 1.6.0 | MIT |
| `uuid` | 14.0.0 | MIT |
| `vfile` | 6.0.3 | MIT |
| `vfile-location` | 5.0.3 | MIT |
| `vfile-message` | 4.0.3 | MIT |
| `web-namespaces` | 2.0.1 | MIT |
| `zwitch` | 2.0.4 | MIT |

## Fonts and pictures of `apps/factory-costs/design-system`

| Item | Licence | Source | Use |
|---|---|---|---|
| Space Grotesk (font) | SIL Open Font License 1.1 | https://github.com/floriankarsten/space-grotesk | named in `tokens.css`; no font file is shipped, the Kiro Crew host's own font is used |
| JetBrains Mono (font) | SIL Open Font License 1.1 | https://github.com/JetBrains/JetBrainsMono | named in `tokens.css`; no font file is shipped |
| `design-system/preview/*.png`, `assets/icon.png` | Apache-2.0 (this repository) | this repository | screenshots of this repository's own page and its icon |

## What the stand and the tests install or run

The stand (`apps/issue-radar-ee/testenv`, `apps/issue-radar-ee/docs/stand.md`) and the trial use
these programs. None is included in this repository or in the bundle.

| Program | Version | Licence | Source | Use |
|---|---|---|---|---|
| GitLab Community Edition | the stand's | MIT | https://gitlab.com/gitlab-org/gitlab-foss | the stand's code host; deployed by the workshop's own script, outside this repository |
| glab | the latest | MIT | https://gitlab.com/gitlab-org/cli | GitLab's CLI, used by the app and the scripts (`brew install glab`) |
| gh | the latest | MIT | https://github.com/cli/cli | GitHub's CLI, used by the app and the scripts (`brew install gh`) |
| Redmine | `5.1` (image `public.ecr.aws/docker/library/redmine:5.1`) | GPL-2.0-or-later | https://www.redmine.org | the stand's separate tracker (`testenv/stand-redmine.sh`) |
| PostgreSQL | `16` (image `public.ecr.aws/docker/library/postgres:16`) | PostgreSQL License | https://www.postgresql.org | the database of the stand's Bitbucket |
| Bitbucket Data Center | `9.4.26` (image `docker.io/atlassian/bitbucket:9.4.26`) | Atlassian's terms; Atlassian's public timebomb licence for testing | https://www.atlassian.com/software/bitbucket/enterprise | the stand's third code host (`docs/stand.md`, "Licences") |
| TeamCity server and agent | `2026.2.1` (images `docker.io/jetbrains/teamcity-server`, `-agent`) | JetBrains TeamCity licence (Professional, free) | https://www.jetbrains.com/teamcity/ | the stand's separate CI (`docs/stand.md`, "Licences") |
| Python | `3.12` (image `public.ecr.aws/docker/library/python:3.12`) | PSF-2.0 | https://www.python.org | CI jobs and the stand's helper containers |
| Playwright for Python, with its Chromium | the latest | Apache-2.0 (Chromium: BSD-3-Clause and others) | https://playwright.dev/python/ | the trial's browser (`testenv/trial/trial-browser.py`) |
| Kiro CLI | the latest (the AI review and replay jobs: `3.10.2`, `review/kiro-cli.sh`) | Kiro's terms | https://cli.kiro.dev | the agent engine the gateways run; installed by its own installer, and in a CI job without it from its release archive checked against a pinned sha256 (#667) |
| uv | the latest | Apache-2.0 OR MIT | https://github.com/astral-sh/uv | runs the tests and builds the release |

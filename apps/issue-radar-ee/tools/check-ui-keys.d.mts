// Types of tools/check-ui-keys.mjs for its test (ui/tests-ee/CheckUiKeys.test.tsx).
type Catalog = Record<string, unknown>
export function merge(a: Catalog, b: Catalog): Catalog
export function layUnder(host: Catalog, own: Catalog): Catalog
export function findProblems(
  ts: typeof import('typescript'),
  host: Catalog,
  own: Catalog,
  sources: Array<{ name: string; text: string }>,
  dynamic?: Map<string, string[]>,
  notKeys?: Map<string, string[]>,
): { read: number; missing: string[]; built: string[] }

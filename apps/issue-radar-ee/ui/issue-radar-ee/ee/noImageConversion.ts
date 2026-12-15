/**
 * #664: a build-time stub for `heic-to/csp`.
 *
 * The host's upload path (`utils/heicImage.ts`) lazy-imports `heic-to/csp` to turn a
 * HEIC image into a bitmap before upload. `heic-to` 1.6.6 is LGPL-3.0 and ships a
 * ~3 MB WebAssembly libheif build. No screen of Issue Radar EE uploads a file
 * (`uploadFiles` is never reached from `ui/`), so the real package would be dead
 * weight — and an LGPL dependency the licence review asked us to drop. `hostSeamShims`
 * in `ui/vite.ee.config.ts` resolves `heic-to/csp` to this stub at build time, so the
 * forked sources stay byte-for-byte equal to upstream and the real package never
 * reaches the bundle. If a page ever did reach it, `heicTo` rejects.
 */
export async function heicTo(): Promise<never> {
  throw new Error('HEIC conversion is not part of this build')
}

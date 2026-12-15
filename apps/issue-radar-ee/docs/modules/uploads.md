# Files attached on GitLab

GitLab keeps a file attached to a description or a comment in the text as a path
relative to the project: `![shot](/uploads/<secret>/<file>)` for a picture,
`[log](/uploads/<secret>/<file>)` for any other file. The issue and merge request pages
draw such a picture in place through the gateway, which reads it from GitLab with the
repository's read account; every link a person clicks opens the file on the code host
(#659). Code: `backend/ee_uploads.py` (the
route), `ui/issue-radar-ee/ee/uploads.ts` and `ui/issue-radar-ee/ee/UploadLink.tsx` (the
page side, used by `components/RefMarkdown.tsx`). Issue #37.

`GET /upload?owner=&repo=&provider=gitlab&host=&path=/uploads/<secret>/<file>`, for the
dashboard owner only (not an agent route). It answers with the file's bytes, or JSON
with `error` and `message`.

## What the page does

`RefMarkdown` renders every description and comment of the two detail pages. Before it
does, `uploadsToGateway` rewrites each attachment of the active GitLab repository:

- a picture, `![…](/uploads/…)` or `<img src=/uploads/…>`, becomes a link to the route
  marked with `#ee-picture`, with the picture's words (or the file's name) as the link
  text;
- a link to any other file, `[…](/uploads/…)`, becomes a link to the route.

`RefMarkdown`'s link override (the same seam its issue and merge request links use)
then draws each link to the route itself (`UploadLink`): a marked one as the picture in
place (`<img src>` at the route), and any other as a plain link. `readUploadLink` hands
it both addresses: the route's, to draw from, and the file's own address on the code
host (`codeHostUrl`: `https://<host>/<owner>/<repo>/uploads/<secret>/<file>`, from the
repository the page shows and the path GitLab wrote), which every link opens in a new
tab: a click on the picture, a link to any other file, and the link a picture the route
refuses is shown as (#659). No link a person can click points at the route: it answers
only the dashboard's session, and a tab in another browser has none (`Token required`).
A link to the route that names another repository or a path of another shape is not
read back, so text cannot choose the host. The dashboard's own markdown never draws these:
it loads no picture from a gateway route ("Media not loaded"), and before it took the
path for a file on this computer ("Image file no longer exists").

An address of the code host itself, any other path and every other forge stay as they
were. The browser sends the dashboard's own sign-in with the request, as for every other
gateway address.

## What the route reads

One call to GitLab per file: `GET /api/v4/projects/:id/uploads/:secret/:filename`
(seen answering with the file for a token on GitLab 18.11). It is sent to
`https://<host>`, or to the forge's local sign-in proxy when it has `via`
(`config.md`, "A GitLab behind single sign-on"), with the token of the repository's
`automation` role (`identities.md`). No redirect is followed.

Before anything is sent, the route refuses:

| Case | Status | `error` |
|---|---|---|
| no `owner`, `repo` or `path` | 400 | `bad_request` |
| not GitLab | 400 | `not_supported` |
| a path not of the shape `/uploads/<8 to 64 hex>/<file>` | 400 | `bad_request` |
| a host not in `dashboard.gitlab_hosts` | 403 | `host_not_allowed` |
| a repository that is not connected | 404 | `repo_not_connected` |
| no credential for the `automation` role on this forge (EE not set up for it) | 404 | `no_read_account` |
| a caller other than the owner, or an agent acting for the owner | 403 | `owner_only` |

The owner's own `glab` login is never used for it: the request comes from the browser,
and without the read account nothing is read.

After GitLab answers:

- 404: `not_found` (404). 401 or 403 in GitLab's own words: `forbidden` (502). Another
  error status, no answer, or a redirect: `forge_error` (502).
- Through `via`, a sign-in page (with a 401 or 403, or with a 2xx for a picture) or a
  401/403 that is not GitLab's own JSON: `sign_in_required` (502), noted for the
  needs-you list like every other call of the app; the next answer through the proxy
  clears the note. A 2xx page for any other file is that file (an `.html` attachment),
  sent as a download.
- More than 25 MB: `too_large` (502).
- A picture whose bytes are not the picture its name says: `not_an_image` (502).

## The answer

- A picture by its extension (PNG, JPEG, GIF, WebP) is sent to be shown: `Content-Type`
  from the extension, never from GitLab, and `Content-Disposition: inline`.
- Any other file, an SVG among them (it can carry script), is a download:
  `application/octet-stream` and `Content-Disposition: attachment` with the file's name.
- Every answer carries `X-Content-Type-Options: nosniff` and
  `Content-Security-Policy: default-src 'none'; sandbox`, so the browser cannot be made
  to run the file as something else, and `Cache-Control: private, max-age=86400`: a file
  under its secret does not change.

Nothing is kept on the gateway. The Approve card's "Screenshots (n)" is unchanged
(`ui.md`): it still counts the pictures and opens the merge request.

## Limits

- GitLab only. GitHub stores an attachment at a full address of its own, which the
  page already shows as any other image or link.
- Not tried against a real GitLab through the page: the route's tests fake GitLab's
  answer (`tests/ee/test_ee_uploads.py`), the page's tests check what it draws
  (`ui/tests-ee/Uploads.test.tsx`).

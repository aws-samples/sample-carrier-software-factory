# Changed files of a merge request

The Approve card lists the files a merge request changes, with the lines added and
removed per file, and marks a binary file. Code: `backend/ee_pull_files.py`.

`GET /pull/files?owner=&repo=[&provider=&host=]&number=[&refresh=1]`, for the
dashboard owner only (not an agent route):

```json
{"owner": "northwind", "repo": "storefront", "provider": "gitlab", "host": "gitlab.example.com",
 "number": 58,
 "head_sha": "3f2a9c1e3f2a9c1e3f2a9c1e3f2a9c1e3f2a9c1e",
 "files": [{"path": "src/cart/offline.ts", "additions": 120, "deletions": 4},
           {"path": "README.md", "additions": 0, "deletions": 1},
           {"path": "__pycache__/cart.cpython-39.pyc", "additions": 0, "deletions": 0, "binary": true}],
 "more": 0,
 "from_cache": false}
```

- `head_sha` is the head commit the list describes, `null` when the code host
  did not say (and with `forge_error`, `not_supported`). The Approve card shows
  the list only when it equals the head its approval is pinned to, and asks again
  with `refresh=1` when it does not.
- `files` holds the first 50 files in the code host's order; `more` is how many
  are not in the list (0 when all are shown).
- `binary: true` marks a binary file (#53); a file that is not binary has no such
  field.
- A merge request whose files cannot be listed answers 200 with `"files": null`,
  `"more": 0`, a `code` and a `message`, never an error page:
  `unlistable` (the code host gives no list, for example a very large change),
  `forge_error` (the read failed; not cached, so the next request tries again),
  `not_supported` (a code host other than GitLab and GitHub).
- Refusals: `bad_request` (400), `repo_not_connected` (404), `owner_only` (403; a
  caller the core's own owner check refuses gets the core's answer, with the code
  in `code`).

Normally one call to the code host per merge request: a GraphQL read of the per-file counts
and the total, without the diff text (GitLab `diffHeadSha`, `diffStats` and
`diffStatsSummary`, GitHub `headRefOid`, `files(first: 50)` and `changedFiles`). A second
call follows only when a listed file counts `+0 −0` (below). The answer is kept per merge request
for as long as its detail is (30 s); `refresh=1` reads again. A request GitLab
throttles (HTTP 429) is sent again by the client, as every GitLab read is.

**Binary files.** A binary file counts 0 lines added and 0 removed, so only a
listed file with `+0 −0` can be one. When the list has such a file, ONE more call
reads the first 100 files of the change with their diffs:

- GitLab `merge_requests/:iid/diffs`: a binary file's diff starts `Binary files `.
- GitHub `pulls/:n/files`: a binary file has no `patch`. Only an added or modified
  file is marked: a rename, a removal, a copy or a mode-only change (`changed`) has
  no patch either, and neither has an empty file (the empty blob `e69de29…`).

A change whose files all have lines costs no second call. A second call that fails
leaves the list without marks; it is kept with the list.

## The Approve card

The card on the merge request page (`ui/issue-radar-ee/ee/ApproveCard.tsx`) reads
the files when it shows. Folded, it names the first 10 open on the card and every
binary file of the list after them too; "Show all N files" unfolds every listed file
and "Show fewer files" folds it back (the owner's choice on !84). A binary file says
"binary" in place of its counts; the files not named are "and N more files". The details
under it hold the review notes and the checks by name.

## Limits

- Not verified live on GitLab or GitHub; tested on hand-written answers. The GitLab
  form of a binary diff was read on a real GitLab commit diff.
- GitLab returns the counts of every file in one answer; a merge request with
  thousands of files makes that answer large (no diff text, counts only).
- A renamed file is listed under its new path only.
- A binary file past the first 100 files of the second read is not marked, and one
  past the first 50 of the list is not named: the card's "and N more files" counts it.

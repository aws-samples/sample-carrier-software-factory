# Tracker

Issues in a separate tracker while code, MRs, CI and merge stay on the forge.

## Upstream

An Issue Radar provider (GitHub, GitLab, Azure) is a single unit: issues, MRs, CI and merge on the same forge. An issue must live where the code lives. A Jira client exists for reading (`dashboard/source_providers/jira.py`), but crews cannot work Jira issues. Crew state (claim, needs-human, tier, skip) is kept in forge labels.

Nearby upstream work, in the core rather than Issue Radar: Bitbucket Server PR reads ([#20946](https://github.com/kirodotdev/KiroCrew/pull/20946), merged), Bitbucket events ([#22483](https://github.com/kirodotdev/KiroCrew/pull/22483), open). The Asana connector was closed ([#11065](https://github.com/kirodotdev/KiroCrew/pull/11065)).

## EE

- Binding: `<app data>/trackers.json` says "this repository on this host takes its issues from this Redmine project".
- All forge calls in Issue Radar go through `provider.client_for(key)`. For a bound repository it returns `TrackedClient` (`backend/redmine_tracker.py`): 13 issue methods (list, detail, timeline, comments, labels, state) go to Redmine, everything else (MR, CI, merge, access) to GitLab.
- The Redmine adapter returns the same structures as the GitLab client, so the watcher, human-answer detection, @mention and the dashboard list work unchanged.
- Labels: Redmine has none; a multi-value custom field `Labels` stands in.
- The `automation` key must belong to a Redmine admin: the adapter reads `/custom_fields.json` and `/users/<id>.json` as automation, and Redmine serves both to admins only. Crews have no tracker role of their own and fall back to that key, so in Redmine a crew acts as an admin (test stand: `testenv/stand-factory/README.md`, "Redmine"). Keep such a key on a test Redmine only. This lasts until the adapter reads the field ids from `GET /projects/<id>.json?include=issue_custom_fields` (any project member may) and tells the app's accounts from people by Redmine user id instead of login; then automation can be a Manager without admin (v0.1 follow-up).
- Logins: Redmine journals carry only id and name; the adapter maps them to logins so "ours vs human" can be told apart.
- API keys: `keys` in `trackers.json` maps a role to a credential reference in `roles.json` (read through the broker) or to the absolute path of a key file. A value with no `/` and no `.` is always a reference, so a bare relative file name no longer works. A reference the broker cannot read, or a key file that cannot be read, refuses the call; only a role with no key at all sends an anonymous request (`identities.md`, "The app's own calls").
- Crews work issues through `ee-tracker` (`list`, `show`, `comment`, `label`; `backend/ee_tracker.py`), a shim name next to `glab` in the EE home's `bin/`. The shim lets only a crew call it, from its own workspace, for the repositories of the bindings that map it, and reads `trackers.json` and `roles.json` from its `shims.json`, never from the caller's environment. A crew cannot close or reopen an issue (the merger closes it); only the triage crew sets `Repos`. Every turn of a Redmine-tracked crew gets a note naming the tool (`ee_tracker.crew_note`, appended to the operator prompt in the nudge); the crew brief is still written for GitHub/GitLab issues. Every call is checked against the binding's Redmine project (`redmine_tracker.issue_in_repo`: Redmine ids are global, and automation's key is an admin's), and so is a `Redmine #n` in a merge request before the merger comments or closes. The triage crew (the crew reconcile recorded as the triage crew of that binding, `triage-crews.json`) acts as `triager` with the binding's own triager tracker key, refused without one, and is the only crew that may set `Repos` (`ee-tracker repos`), on an open issue with no `tier::` label yet, to repositories bound to the same Redmine project; its turns get a note naming that command. Work crews use automation's key, so `ee-tracker label` refuses them every decision label (`tier::*`, `crew:*`, `*`) apart from the two a crew writes itself, the claim `crew: in progress` and `crew: needs human`; only the triage crew sets the rest (parity with T21 on GitLab). A repo that renames those two or grants more `crew:` labels is refused them here (the shim reads no repo settings). Until T15 (2026-11-08) this was a prototype script outside the release, explained by hand in `extra_prompt`, so a crew on the release could not reach its Redmine issues at all.
- Status changes show in the timeline as "closed this as completed" / "reopened", like GitLab; label colours are returned without `#`, like the other providers.

## Verified (stand, Redmine 5.1 in docker, 2026-10-22/23)

- The `ee/webapp` issue list in the dashboard API comes from Redmine; later `ee/service` too.
- Crew Beta read Redmine #1, investigated the repository, commented and set `crew: needs human`, all in Redmine.

## Limits

- Only Redmine is implemented. Jira or Asana would be a new adapter of the same interface (Redmine is about 600 lines).
- Crew state is still labels (the `Labels` field in Redmine).

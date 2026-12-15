# Requests to Kiro Crew

Drafts of what Issue Radar EE needs from the core and cannot do as an app. Each
one is written to be filed as is in
[kirodotdev/KiroCrew](https://github.com/kirodotdev/KiroCrew) issues.

## Agents must not write into app folders or the gateway's data

**Draft, not filed yet (T18c).**

### Summary

An agent's sandbox can write the code and data of the gateway it runs under:
installed apps' folders, the core's own virtualenv and the launcher on `PATH`.
The vault is hidden from agents, but a secret the gateway reads on an agent's
behalf is only as safe as the gateway's code, and an agent can rewrite that code.
Please make these paths read-only (or hidden) inside the agent sandbox, with a
way for an app to name the few subfolders its agents must write.

### What we measured

Stock Kiro Crew v0.12.0 on Amazon Linux 2023, a crew session's shell under the
OS sandbox (`wrap_argv`), as the gateway's user:

| Path (under the gateway user's home) | Inside the sandbox |
|---|---|
| `.kiro/crew/.vault/` | hidden (good) |
| `.kiro/crew/.env` | reads 0 bytes (good) |
| `/proc/<pid>/environ` of processes outside the sandbox | refused (good) |
| `.kiro/crew/apps/<app>/backend/` (the app's Python code) | writable |
| `.kiro/crew/apps/<app>/data/` (the app's state, e.g. the commands its steps run) | writable |
| the core venv's `site-packages/` | writable |
| `.local/bin/` (the `kirocrew` launcher) | writable |
| `.bashrc` and other login-shell files | writable |

The agent file-edit tool gate refuses some of these (config files, `app-sources/`),
but a shell command in the sandbox is not stopped.

### Why it matters

Issue Radar EE gives each role its own forge account. The merger's token is the
only one allowed to merge, and it lives in the vault so that no crew can read it.
A crew that edits `apps/issue-radar-ee/backend/` (or a `.pth` file in
`site-packages`) changes what the gateway runs at its next start, including the
code that reads the vault and decides whether a person approved. So the vault
protects the secret from reads, not from use. Today the only backstop is a rule
the forge enforces (a required human approval), which GitLab Free/CE does not
offer.

### What we ask for

1. In the agent sandbox, make read-only: `<data home>/apps/` (every app's code
   and data), the core's install (its venv and the launcher), and the files the
   gateway's own login shell sources.
2. A manifest field for an app to name the subfolders its agents may write (for
   example a scratch folder), so that nothing else under `apps/<name>/` is
   writable.
3. The same paths refused by the agent file-edit tool gate, as `app-sources/` is
   today.
4. Hide the vault of every data home of the OS user, not only the default one
   and the running gateway's: with a second gateway (`KIROCREW_HOME=~/gw-b`),
   the first gateway's crews can read `~/gw-b/.vault` (from the sandbox code in
   v0.12.0, `sandbox_tiers.py`).

### What would not be enough

- Mode bits: agents run as the gateway's OS user, so they own these files.
- Hiding the vault alone: it is already hidden, and the gap is the code that
  reads it.

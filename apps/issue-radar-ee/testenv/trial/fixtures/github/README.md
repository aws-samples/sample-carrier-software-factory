# github.com, as `trial-browser.py` expects it

Fixture pages of the GitHub flows `trial-browser.py gh-app` and `gh-app-delete` drive, written
from GitHub's documentation and never compared with github.com itself. They carry the selectors
of `../../browser_pages.py`; the first live trial checks both, and a change GitHub makes is a change
there and here.

| Page | GitHub's address | Documented in |
|---|---|---|
| `login.html` | `/login`, sent to `/session` | "Signing in to GitHub" |
| `two-factor.html` | `/sessions/two-factor/app` | "Accessing GitHub using two-factor authentication" |
| `sudo.html` | `/sessions/sudo` | "Sudo mode" |
| `create-app.html` | `/settings/apps/new`, after the gateway's manifest form | "Registering a GitHub App from a manifest" |
| `install.html` | `/apps/<slug>/installations/new` | "Installing your own GitHub App" |
| `advanced.html` | `/settings/apps/<slug>/advanced`, its delete dialog | "Deleting a GitHub App" |

`{{name}}` marks what the fake server of `tests/install/test_trial_browser.py` fills in. The
server, not these pages, decides where each form goes next, as github.com does.

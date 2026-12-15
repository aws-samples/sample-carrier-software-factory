"""Every selector `trial-browser.py` uses, in one file (docs/designs/lifecycle-stand.md, step 6).

Three kinds of page: Kiro Crew's dashboard (the chat), Issue Radar EE's own pages (the accounts
of one repository, the gateway's form page for github.com), and github.com. The dashboard and EE
selectors are read from their sources: the core's built dashboard (`data-composer-input`,
`data-role`, `message-bubble`, the stop button's `stop-button-*`) and EE's `ui/issue-radar-ee/ee/`
(`RepoSetupBlock.tsx`, `CreateAccounts.tsx`, `GithubApps.tsx`) and
`src/kirocrew_ee/issue_radar/backend/ee_github_pass.py` (the form page).

The github.com selectors are written from GitHub's documented flows and were never tried on
github.com: the App manifest flow ("Registering a GitHub App from a manifest": the manifest form,
"Create GitHub App for <owner>", the install page), sign-in with a password and an authenticator
code, sudo mode, and "Deleting a GitHub App". The fixtures under `fixtures/github/` carry the same
selectors; the first live trial checks them, and a change GitHub makes is a change here and in
those fixtures only.
"""
from __future__ import annotations

# ---------------------------------------------------------------- the dashboard (Kiro Crew)

#: The chat's input (a rich-text editor). The side chat's input is never the one.
COMPOSER = "[data-composer-input]:not([data-side-chat-input] [data-composer-input])"
#: One message of the agent, and its text.
ASSISTANT = '[data-role="assistant"]'
BUBBLE = ".message-bubble"
#: Shown while a turn runs: the stop button in any of its states, the live thinking line.
BUSY = '[data-testid^="stop-button"], [data-testid="thinking-live-line"]'
#: The chat's own page.
CHAT_PATH = "/chat"
#: What a fresh home shows over the page first, and how each is closed (`dev-and-test.md`):
#: the onboarding, the update offer, and the tour of the pages ("Skip").
OVERLAYS = ('text="Skip all setup"', 'role=button[name="Continue"s]', 'text="Remind me tomorrow"',
            'role=button[name="Skip"s]')
#: The first-run tour (`components/OnboardingFlow.tsx`) opens on a fresh browser and moves the page
#: (to Schedule): it is skipped by the flags it writes when it ends (`hooks/useTheme.tsx`), set
#: before the dashboard's own script reads them, on the gateway's origin only (#276, items 3 and 4).
ONBOARDED_KEYS = ("mc-onboarded", "mc-privacy-acked", "mc-import-onboarded")
#: The frame an app's page shows while its bundle loads ("Loading Issue Radar EE..."): a page is
#: taken only once it is gone (#276, item 3).
LOADING = r"^\s*Loading Issue Radar EE"
#: What `press` presses: a button or a link by its whole name (#276, item 2).
PRESS_ROLES = ("button", "link")

# ---------------------------------------------------------------- Issue Radar EE

#: `setupLink.ts`: the address that opens one repository's accounts.
ACCOUNTS_PATH = "/apps/issue-radar-ee?setup=accounts&repo={repo}"
#: GitLab: "Create the accounts for me" (`setupCopy.ts`, `CREATE_COPY.button`) and its rows.
GL_CREATE = '[data-testid="ee-repo-create-accounts"]'
GL_ROW = '[data-testid^="ee-create-row-"]'
GL_FAILED = '[data-testid="ee-create-failure"], [data-testid="ee-create-forge-said"], [data-testid="ee-create-cannot"]'
#: GitHub: the pass's one button (start, continue, again) and one row per App (`data-state`).
GH_START = '[data-testid="ee-gh-start"]'
GH_ROW = '[data-testid^="ee-gh-app-"]'
#: The gateway's own form page: its one button sends the manifest to github.com.
GH_FORM_SEND = 'form[action^="https://github.com/"] button[type="submit"]'
#: "Connect a repository" (`EeConnectDialog.tsx`): its address (`hashPlace.ts`, `#/connect`), the
#: dialog, its two fields and its button; `gl-accounts` connects a repository that is not (#276, item 6).
CONNECT_PATH = "/apps/issue-radar-ee#/connect"
CONNECT_DIALOG = "Connect a repository"
CONNECT_URL = "#ee-connect-url"
CONNECT_TOKEN = "#ee-connect-token"
CONNECT_SUBMIT = "Connect"
#: A GitLab address the gateway does not allow yet: the dialog's row button (#303, item 3).
CONNECT_ALLOW = "Allow this address"
#: #454 item 3: on a factory gateway `#/connect` shows "Start the factory" (`factoryStart.tsx`,
#: `FactoryChoice`); the dialog is behind its "Connect a repository" link.
CONNECT_CHOICE = '[data-testid="ee-choice-connect"]'
#: The repository's Setup page (`hashPlace.ts`, `#/settings/repo` with `repo=<provider>:<host>:<path>`).
SETUP_REPO_PATH = "/apps/issue-radar-ee#/settings/repo?repo={repo}"
#: #454 item 4: "Who approves merges" (`RepoSetupBlock.tsx`): its inline field, its Save, the
#: "Change" that opens it again once it is done, and the line that refuses what was typed.
APPROVERS_FIELD = "#ee-repo-approvers"
APPROVERS_SAVE = '[data-testid="ee-repo-approvers-save"]'
APPROVERS_CHANGE = '[data-testid="ee-repo-toggle-approvers"]'
APPROVERS_INVALID = '[data-testid="ee-repo-approvers-invalid"]'
#: #454 item 5: "Add a crew" on the Setup page, and the core's crew editor it opens
#: (`crews.editor`: `aria_create`, `title_create`, `name_label`, `submit_create`).
#: #491: once the Crews line is done the button is only drawn after that line's "Change".
ADD_CREW = '[data-testid="ee-repo-add-crew"]'
CREWS_CHANGE = '[data-testid="ee-repo-toggle-crews"]'
#: #509: the Crews line (`Line`, `data-state` done/todo/wait/bad). While a crew has no account of
#: its own the line is open and draws neither "Add a crew" nor "Change": on GitLab its one button
#: then creates the missing crew accounts, else it holds only the paste fields.
CREWS_LINE = '[data-testid="ee-repo-line-crews"]'
CREW_ACCOUNTS_CREATE = '[data-testid="ee-repo-create-crew-accounts"]'
CREW_DIALOG = "Create a new Crew"
CREW_HEADING = "New Crew"
CREW_NAME = "Name"
CREW_CREATE = "Create Crew"
#: "Use the factory's merger" (`FactoryMerger.tsx`): the preview's address (`hashPlace.ts`,
#: `#/settings/repo/merger` with `repo=<provider>:<host>:<path>`), the button that reads the plan
#: (also "Read the plan again" after a change), the plan, its "Change it", and the error box.
MERGER_PATH = "/apps/issue-radar-ee#/settings/repo/merger?repo={repo}"
MERGER_START = '[data-testid="ee-factory-merger"]'
MERGER_PLAN = '[data-testid="ee-factory-merger-plan"]'
MERGER_APPLY = '[data-testid="ee-factory-merger-apply"]'
MERGER_ERROR = '[data-testid="ee-setup-error"]'
#: The plan's title once a change did not happen in full (`factoryMerger.failed`).
MERGER_FAILED = "Not everything was changed"
#: #457: an issue's page (`hashPlace.ts`, `#/issues/<n>` with `repo=<provider>:<host>:<path>`) and
#: its design (`DesignCard.tsx`, `DesignPartsPanel.tsx`): the button that opens the design chat
#: ("Design in chat", "Open the design chat", "Change the design"), "Hand over to the factory"
#: (also "Continue" of a hand-over cut short; `aria-disabled` with the reason beside it while it
#: cannot be pressed), the refusal, the line of a hand-over cut short, and the box that stands
#: once the steps are issues, with one row per step.
ISSUE_PATH = "/apps/issue-radar-ee#/issues/{n}?repo={repo}"
DESIGN_CHAT = '[data-testid="ee-design-chat"]'
DESIGN_HANDOVER = '[data-testid="ee-design-handover"]'
DESIGN_WHY_NOT = '[data-testid="ee-design-why-not"]'
DESIGN_ERROR = '[data-testid="ee-design-error"]'
DESIGN_UNFINISHED = '[data-testid="ee-design-unfinished"]'
DESIGN_FILED = '[data-testid="ee-design-progress"]'
DESIGN_PART = '[data-testid^="ee-design-part-"]'
#: #491: the "Needs you" list of the Overview (`hashPlace.ts`, `#/overview/needs-you`;
#: `NeedsYouPanel.tsx`), and the "Open a chat" of the row that names issue n
#: (`RouteChatButton.tsx`, `ee-row-route-chat-<n>`) with the line it shows when the chat did not open.
NEEDS_YOU_PATH = "/apps/issue-radar-ee#/overview/needs-you?repo={repo}"
NEEDS_YOU_LIST = '[data-testid="ee-needs-you"]'
NEEDS_YOU_CHAT = '[data-testid="ee-row-route-chat-{n}"]'
NEEDS_YOU_CHAT_ERROR = '[data-testid="ee-row-route-chat-{n}-error"]'

# ---------------------------------------------------------------- github.com

GITHUB = "https://github.com"
#: Sign in (`/login`, `/session`).
# GitLab's own sign-in form (#459): the person's login and password, then its button.
GL_SIGNIN_LOGIN = "#user_login"
GL_SIGNIN_PASSWORD = "#user_password"
GL_SIGNIN_SUBMIT = '[data-testid="sign-in-button"], button[type="submit"][name="button"], input[type="submit"][name="commit"]'
SIGNIN_LOGIN = "#login_field"
SIGNIN_PASSWORD = "#password"
SIGNIN_SUBMIT = 'input[type="submit"][name="commit"]'
#: Two-factor with an authenticator app (`/sessions/two-factor/app`), also in sudo mode.
TOTP = "#app_totp"
TOTP_SUBMIT = 'button[type="submit"]:has-text("Verify")'
#: Sudo mode: "Confirm access" with the password.
SUDO_PASSWORD = "#sudo_password"
SUDO_SUBMIT = 'button[type="submit"]:has-text("Confirm")'
#: The manifest form GitHub shows after the gateway's form arrives (`/settings/apps/new`).
#: Checked on live github.com 2026-12-11 (cold-run journal step 17, #695): the old selector,
#: `button[type="submit"]:has-text("Create GitHub App")`, matched nothing there; the submit
#: is an `<input>` now. The old one stays first, for the pages in `fixtures/github/`.
CREATE_APP = 'button[type="submit"]:has-text("Create GitHub App"), input[type="submit"][value^="Create GitHub App"]'
#: The install page (`/apps/<slug>/installations/new`): only the repository of the trial.
INSTALL_SELECTED = "#install_target_selected"
#: Checked on live github.com 2026-12-11 (journal step 17, #695): the search box sits behind a
#: "Select repositories" button (`trial-browser.py`, `install`) and is labelled "Search for a
#: repository". The old selector, `input[aria-label="Select repositories"]`, stays first.
INSTALL_REPO_SEARCH = 'input[aria-label="Select repositories"], input[aria-label="Search for a repository"]'
#: Checked on live github.com 2026-12-11 (journal step 17, #695): the rows are
#: `role="menuitem"`. The old selector, `[role="option"]:has-text("{repo}")`, stays first.
INSTALL_REPO_OPTION = '[role="option"]:has-text("{repo}"), [role="menuitem"]:has-text("{repo}")'
INSTALL_SUBMIT = 'button[type="submit"]:has-text("Install")'
#: An App's settings, "Advanced" (`/settings/apps/<slug>/advanced`), and its delete dialog.
SETTINGS_ADVANCED = GITHUB + "/settings/apps/{slug}/advanced"
DELETE_OPEN = 'button:has-text("Delete GitHub App")'
#: The dialog asks for the App's name: 'To confirm, type "<name>" in the box below'.
DELETE_DIALOG = 'dialog[open], [role="dialog"]'
DELETE_NAME_RE = r'type\s+["\u201c]([^"\u201d]+)["\u201d]'
DELETE_CONFIRM_INPUT = 'input[name="verify"]'
DELETE_CONFIRM = 'button[type="submit"]:has-text("delete this GitHub App")'
#: Where GitHub goes after a delete: the account's list of Apps.
APPS_LIST = GITHUB + "/settings/apps"

# ---------------------------------------------------------------- the pictures' regions (#267)

#: A named part of a dashboard page that a picture of the trial's list may be of
#: (`checks/pictures.py`, the fourth field). `RepoSetupBlock.tsx`: one repository's block of the
#: Setup page, with its accounts.
#: A page of the app (its `#` place) and the mark it shows once it has drawn what it is about, not
#: its loading frame (#303, item 7): a picture of such a place waits for its mark.
PAGE_MARKS = {
    "#/setup": '[data-testid="ee-setup-page"]',
    "#/settings/repo": '[data-testid="ee-repo-setup"]:not([data-status="unknown"])',
}

REGIONS = {
    "repo-setup": '[data-testid="ee-repo-setup"]',
}

#: A picture of the trial's list that shows the result of a button: the button pressed in the
#: same page session before the picture, and what shows when it is done (`SetupPage.tsx`, step 7:
#: the result of "Verify the repository" is not kept, a page opened again does not show it).
BEFORE = {
    "setup-verified": ('[data-testid="ee-verify-run"]', '[data-testid="ee-verify-ok"]'),
}

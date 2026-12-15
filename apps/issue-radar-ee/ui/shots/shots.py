"""Screenshot the views of the harness (see README.md).

usage: uv run --no-project --with playwright python shots.py <base url> <out dir> [view ...]
"""
import struct
import sys
import zlib
from pathlib import Path

from playwright.sync_api import sync_playwright

# The repository-setup views, by the number of their mockup view.
NAMES = {"2": "02-first-left", "8": "08-second-left", "9": "09-partly-done", "10": "10-all-set",
         "11": "11-list-three-states", "12": "12-connected-old-way",
         # The accounts mockup: "create the accounts for me".
         "a1": "acc-01-gitlab-create", "a2": "acc-02-gitlab-fallback", "b1": "acc-03-creating", "b2": "acc-04-created",
         "b3": "acc-05-one-failed", "b4": "acc-05b-refused-by-gitlab", "e1": "acc-13-second-reused", "e2": "acc-14-crew-account",
         # The Accounts page.
         "acc9": "09-accounts-fine", "acc10": "10-accounts-attention", "accx": "accounts-other-rows"}
# Views shot after a click, and what must be on the page before the shot.
CLICK = {"d10x": ('[data-testid="ee-design-final"]', '[data-testid="ee-design-final-error"]'),
         "d10a": ('[data-testid="ee-design-final"]', '[data-testid="ee-design-final-error"]'),
         "b1": ('[data-testid="ee-repo-create-accounts"]', '[data-testid="ee-create-row-triager"][data-state="creating"]'),
         "b3": ('[data-testid="ee-repo-create-accounts"]', '[data-testid="ee-create-failure"]'),
         "b4": ('[data-testid="ee-repo-create-accounts"]', '[data-testid="ee-create-forge-said"]'),
         # The Settings rail open on the Overview: the row "Setup".
         "irail": ('button:has-text("Settings")', 'button[title="Setup"]')}
# The setup page's role cards with their how-to open (#48). Kept apart from the
# table above, which other work extends.
NAMES.update({"48-github": "48-roles-github", "48-gitlab": "48-roles-gitlab"})
# #539: the setup page opened by `?runs=<binding>.merger`: the merger step with its Last runs open.
NAMES.update({"539-runs": "539-step-runs-from-the-address"})
# #518, #568: step 1 of the setup page on a gateway that serves no repository: its normal state as
# warnings (before), plain (after).
NAMES.update({"518-before": "518-added-gateway-check-before", "518-after": "518-added-gateway-check-after"})
# #538: step 1 on a gateway with two repositories, each warning naming its repository or code host.
NAMES.update({"538": "538-check-warnings-two-repositories"})
# #688: two repositories, the GitHub one selected in the rail: step 1's warnings in GitHub's words, step 4.
NAMES.update({"688": "688-setup-github-selected"})
# #708: the setup check names a switch that is on and lacks its merger step or triage crew; the factory line where this gateway does not merge.
NAMES.update({"708-check": "708-check-switch-gaps", "sf708": "708-factory-not-merged-here",
              "sf708on": "708-turn-on-plan-under-merging-line"})
# The accounts mockup, GitHub: the pass that creates the Apps.
NAMES.update({"g800": "800-github-limit-used-up"})
NAMES.update({"c1": "06-github-create", "c1f": "06b-github-form-open", "c2": "07-github-returned", "c2n": "07b-github-form-out", "c2k": "07c-github-key-lost", "c3": "08-github-refused", "c4": "08b-github-done"})
# The factory in the repository: not installed (GitLab, GitHub), installed.
NAMES.update({"uf1": "uf1-use-factory-button", "uf2": "uf2-use-factory-plan", "uf3": "uf3-use-factory-done",
              "uf4": "uf4-use-factory-plan-rights", "uf5": "uf5-merger-fails-rights", "uf6": "uf6-use-factory-plan-own-account"})
NAMES.update({"sf0": "sf0-factory-not-read-here", "sf1": "sf1-no-factory-gitlab", "sf1g": "sf1g-no-factory-github", "sf2": "sf2-factory-installed"})
# #579: the same repository with a copy of the factory older than the gateway's release (sf2 is the copy at the release).
NAMES.update({"c579": "579-copy-behind", "c579n": "579-copy-behind-no-tag"})
# #79: the link to one repository's accounts, opened from the Overview.
NAMES.update({"l79gl": "79-link-gitlab", "l79gh": "79-link-github"})
# #570: the access check of a GitHub repository whose crew App has no Workflows: Read and write.
NAMES.update({"570-before": "570-workflows-before", "570-after": "570-workflows-after"})
# #586: the Crews line in the desktop app, and while the GitHub pass has not answered.
NAMES.update({"586-desktop": "586-desktop-open-in-browser", "586-checking": "586-crews-checking",
              "586-header": "586-block-checking"})
# The Accounts page with a row opened (view 11) and its Remove box (view 12): clicks, each with what must show after it.
NAMES.update({"acc11": "11-account-manage", "acc11b": "11b-account-renewed-strays", "acc12": "12-account-remove"})
STEPS = {"c1f": [('[data-testid="ee-gh-start"]', '[data-testid="ee-gh-again"]')],
         "g800": [('[data-testid="ee-gh-start"]', '[data-testid="ee-gh-error"]')],
         "uf2": [('[data-testid="ee-factory-merger"]', '[data-testid="ee-factory-merger-plan"]')],
         "uf4": [('[data-testid="ee-factory-merger"]', '[data-testid="ee-factory-merger-plan"]')],
         "uf6": [('[data-testid="ee-factory-merger"]', '[data-testid="ee-factory-merger-own"]')],
         "uf3": [('[data-testid="ee-factory-merger"]', '[data-testid="ee-factory-merger-plan"]'),
                 ('[data-testid="ee-factory-merger-apply"]', '[data-testid="ee-repo-line-factory"][data-state="done"]')],
         "i140": [('[data-needs-ref="issue-131"] button.font-bold', '[data-testid="ee-needs-you-chip"]')],
         "i139a": [('[data-testid="owner-request-approve"]', '[data-testid="owner-request-outcome"]')],
         "i632a": [('[data-testid="owner-request-approve"]', '[data-testid="owner-request-outcome"]')],
         "acc11": [('[data-testid="ee-account-manage-gl-crew-gamma"]', '[data-testid="ee-account-panel-gl-crew-gamma"]')],
         "acc11b": [('[data-testid="ee-account-manage-gl-crew-gamma"]', '[data-testid="ee-account-panel-gl-crew-gamma"]'),
                    ('[data-testid="ee-account-panel-renew-gl-crew-gamma"]', '[data-testid="ee-account-renewed-gl-crew-gamma"]:not(:empty)')],
         "acc12": [('[data-testid="ee-account-manage-gl-crew-gamma"]', '[data-testid="ee-account-panel-gl-crew-gamma"]'),
                   ('[data-testid="ee-account-panel-remove-gl-crew-gamma"]', '[data-testid="ee-account-remove-confirm-gl-crew-gamma"]')]}
# #80: "New product on the factory" beside "Setup" on a gateway with no repository: the connect
# dialog closed (it opens the setup page), then "Skip" (upstream's welcome screen with the bar).
NAMES.update({"f80": "f80-new-product-button"})
# #389: the connect dialog after a GitLab behind single sign-on answered with its sign-in: the proxy field.
NAMES.update({"c389": "389-connect-sign-in-proxy"})
# Fields typed before the steps: (selector, text). The token is a made-up value of the harness.
FILL = {"c389": [("#ee-connect-url", "https://gitlab.acme-labs.example/northwind/storefront"),
                 ("#ee-connect-token", "glpat-harness-not-a-token")]}
STEPS.update({"c389": [('button:has-text("Connect")', "#ee-connect-proxy")]})
# #679: the connect dialog on a GitHub address, first (no account yet) and one the stored token cannot read.
NAMES.update({"c679g": "679-connect-github-first", "c679n": "679-connect-token-does-not-reach",
              "c679u": "679-connect-reach-not-checked", "c679k": "679-connect-token-left-off",
              "c679r": "679-connect-token-replaces-host-token"})
FILL.update({"c679g": [("#ee-connect-url", "https://github.com/northwind/storefront")],
             "c679n": [("#ee-connect-url", "https://github.com/northwind/coldtest")],
             "c679u": [("#ee-connect-url", "https://github.com/northwind/storefront")],
             "c679k": [("#ee-connect-url", "https://github.com/northwind/storefront")],
             "c679r": [("#ee-connect-url", "https://gitlab.example.com/northwind/coldtest")]})
# Opened before the fields are typed: (what to click, what shows then).
OPEN_FIRST = {"c679r": ("text=Connect repo", "#ee-connect-url")}
# After the fields: an element the dialog's scrolling column must show (the person's unmarked row).
SHOW_AFTER_FILL = {"c679n": '[data-testid="ee-connect-account-you"]', "c679u": '[data-testid="ee-connect-account-you"]'}
# #708: "Turn on" on the set-up block's merging line where the factory is: the plan opens under that line.
STEPS.update({"sf708on": [('[data-testid="ee-repo-merging-on"]', '[data-testid="ee-repo-line-merging"] [data-testid="ee-factory-merger-plan"]')]})
# The dialog closes from its backdrop, which the dialog covers in the middle: a third item is where to click.
STEPS.update({"f80": [('[aria-label="Close the connect dialog"]', '[data-testid="ee-setup-skip"]', {"x": 8, "y": 8}),
                      ('[data-testid="ee-setup-skip"]', '[data-testid="ee-shell-factory-start"]')]})
SETUP_ROLES = ("operator", "automation", "triager", "merger")
# The Overview of the issue screens: file name, the harness view, and what to scroll to the top.
ISSUES = {"i1": ("01-needs-you", "i1", None),
          "i1b": ("01b-needs-you-numbers", "i1", '[data-testid="ee-needs-you-group-approve"]'),
          "i12": ("12-nothing-needs-you", "i12", None),
          "i13": ("13-something-wrong", "i13", None), "irail": ("settings-rail-setup", "i12", None),
          "isetup": ("tile-setup-not-finished", "isetup", None), "iunread": ("tile-setup-not-known", "iunread", None),
          # The same views on the routes' own answers, and a list that cannot name its Approve rows yet.
          "r1": ("route-01-needs-you", "r1", None), "r12": ("route-12-nothing-needs-you", "r12", None),
          "r13": ("route-13-something-wrong", "r13", None), "rstale": ("route-stale-default-branch", "rstale", None),
          # A factory install (issue #79): rows and counts from the merger's report; a merger that reports nothing.
          "f1": ("factory-01-approve-and-merged", "f1", None), "f1n": ("factory-01n-merger-does-not-report", "f1n", None),
          "f1w": ("factory-01w-waits-list-being-read", "f1w", None),
          # #50: an old list, as after a gateway restart, reads by itself; the mark after the tile's title.
          "n50ny": ("50-needs-you-reads-old-list", "n50ny", None),
          # #100: the Fix group between Approve and Answer.
          "ifix": ("100-fix-group", "ifix", '[data-testid="ee-needs-you-group-fix"]'),
          # #140: a click on a row's issue, with a search, a label and the closed list left from the last visit.
          "i140": ("140-row-opens-its-section", "i140", None),
          # #166: Stop and Hard stop on the Overview, the question Hard stop asks, and the stopped line.
          "gw-run": ("166-gateway-running", "gw-run", None), "gw-hard-ask": ("166-gateway-hard-stop-asks", "gw-hard-ask", None),
          "gw-stopped": ("166-gateway-stopped", "gw-stopped", None),
          # #790: the same line after a drain paused the factory, asked from a terminal.
          "gw-drained": ("790-gateway-paused-by-drain", "gw-drained", None),
          # #139: what an agent asked to do as the owner (ee-owner), then the first one approved.
          "i139": ("139-asked-to-act-as-you", "i139", None),
          "i139a": ("139b-approved-and-ran", "i139", None),
          # #632: the same request answered with a `javascript:` address: "Open it" is no link; and
          # a release notice whose bundle address is `javascript:`: no bundle link.
          "i632a": ("632-open-it-javascript-address", "i632", None),
          "r632": ("632-release-bundle-javascript-address", "r632", '[data-testid="ee-release-offered"]'),
          # #347: the Needs you list with the route group (a row of each kind), after Fix and before Answer.
          "rt1": ("route-needs-you", "rt1", '[data-testid="ee-needs-you-group-route"]'),
          # #512: the free-hands panel under Needs you, and the same Overview without it.
          "f512": ("512-free-hands", "f512", '[data-testid="ee-free-hands"]'), "f512b": ("512b-no-panel", "f512b", None),
          # #517: one repository of this gateway without an app account here: the notice and its link.
          "i517": ("517-overview-no-app-account", "i517", None),
          # #711: "Merges here" and "Triages here" on and nothing merging or triaging: two Stopped rows.
          "n711": ("711-needs-you-merging-and-triage-idle", "n711", '[data-testid="ee-needs-you-group-stopped"]'),
          # #711: the free-hands panel with the tier::5 row's crews at their limit, and why it waits.
          "f711": ("711-free-hands-busy-why", "f711", '[data-testid="ee-free-hands"]'),
          # #711: the busy tier::5 row alone, at twice the pixels, so its "Waiting: ..." line reads.
          "f711z": ("711-free-hands-busy-row-closeup", "f711", '[data-testid="ee-free-hands"]')}
# #711: the views shot as one element, not the window: what the picture is about and nothing else.
CROP = {"n711": '[data-testid="ee-needs-you-group-stopped"]', "f711": '[data-testid="ee-free-hands"]',
        "f711z": '[data-testid="ee-free-hands-row"]:has-text("Hands busy")'}
# #711: the views drawn at twice the pixels (a close-up of small text).
ZOOM = {"f711z"}
CLICK["gw-hard-ask"] = ('[data-testid="ee-gateway-hard-stop"]', '[role="dialog"]')
# The issues mockup: the design card on the issue page (d5c is a chat at work, which the mockup does not draw).
DESIGN = {"d5o": "iss-05o-other-chats", "d7o": "iss-07o-ready-other-chats",
          "d5": "iss-05-design", "d5c": "iss-05c-designing", "d7": "iss-07-design-ready", "d7b": "iss-07b-no-handover-yet",
          "d580": "580-design-order-before-handover",
          "d590": "590-design-card-scrolls",
          "d768": "768-design-ready-step-text",
          "d8h": "iss-08h-handing-over",
          # #37: a picture and a log file GitLab stores with the project, on the issue page.
          "u37": "iss-37-attachments",
          # A handed-over design: its steps (views 9 and 10 of the mockup) and its last merge request.
          "d9": "iss-09-steps-moving", "d9n": "iss-09n-merger-does-not-report", "d10": "iss-10-steps-done",
          "d10x": "iss-10x-cannot-open", "d10a": "iss-10a-crew-auto-merge-on",
          "d10o": "iss-10o-final-open", "d10g": "iss-10g-final-open-by-crew", "d10m": "iss-10m-merged",
          "d10h": "iss-10h-merged-by-hand", "d10k": "iss-10k-final-closed", "d10u": "iss-10u-final-not-known"}
# The views of a handed-over design wait for its progress card, not for the design card.
HANDED = ("d9", "d9n", "d10", "d10x", "d10a", "d10o", "d10g", "d10m", "d10h", "d10k", "d10u")
NAMES.update(DESIGN)
# The merge request page and the issue page: file name, harness view, window width, what must be on the page,
# what to click first. A 760px window shows the list or the page, not both, so the narrow view opens the page from its card.
PAGES = {"i2": ("02-approve", "i2", 1260, "ee-approve-card", None),
         # #686: the choice page of a factory gateway; its configure card after a press (the message,
         # Send and Cancel); the same press in the bar above view 12, whose message names the storefront.
         "f686c": ("686-choice-page", "f686c", 1260, "ee-shell-choice", None),
         "f686p": ("686-configure-card-message", "f686p", 1260, "ee-configure-preview", '[data-testid="ee-choice-configure"]'),
         "f686b": ("686-configure-bar-message", "f686b", 1260, "ee-configure-overlay", '[data-testid="ee-shell-factory-configure"]'),
         # #662: the issue page while a crew of this gateway works on it: its chat, beside "Open a chat".
         "c662": ("662-crew-chat-on-issue", "c662", 1260, "ee-crew-chat", None),
         "c662m": ("662-crew-chat-on-merge-request", "c662m", 1260, "ee-crew-chat", None),
         # #660: "Chat about this MR" beside Review on an open merge request.
         "mr660": ("660-chat-about-this-mr", "i2", 1260, "ee-mr-chat", None),
         "i2b": ("02b-approve-details-open", "i2", 1260, "ee-approve-card", '[data-testid="ee-approve-card"] summary'),
         "i2c": ("02c-approve-narrow", "i2", 760, "ee-approve-card", "text=Show the app version in the footer"),
         "i3": ("03-answer", "i3", 1260, "ee-issue-question", None),
         "i4": ("04-set-tier", "i4", 1260, "ee-issue-needs-you", None),
         # #751: the address of a merged issue opens it in the closed list, with "Closed by !57 · merged";
         # a751b is the same address before #751, when the open list said it does not hold the issue.
         "a751": ("751-closed-issue-address", "a751", 1260, "ee-issue-closed-by", None),
         "a751b": ("751-closed-issue-address-before", "a751", 1260, "ee-place-not-found", None),
         # The New Crew dialog, opened from the repository block: "Arm auto-merge when green" is off.
         # #50: the Merge Requests view just opened; the mark at the foot of the list until the read answers.
         "n50mr": ("50-merge-requests-reading", "n50mr", 1260, "ee-pr-list-open-read", None),
         # #380: a crew just clicked, its page not read yet (cr380) and read (cr380b).
         "cr380": ("380-crew-page-reading", "cr380", 1260, "crew-row-c_homer", None),
         "cr380b": ("380b-crew-page-read", "cr380b", 1260, "crew-page", None),
         # #654: crew Homer's page after Resume; the before view answers as a gateway before #654 did.
         "r654": ("654-crew-resumed", "r654", 1260, "crew-resume-note", '[data-testid="crew-pause-toggle"]'),
         "r654-before": ("654-crew-resumed-before", "r654-before", 1260, "crew-resume-note", '[data-testid="crew-pause-toggle"]'),
         # #347: the parent's page with its route and every state (rt2), a step's page (rt3), the Graph on the route (rt4).
         "rt2": ("route-parent-page", "rt2", 1260, "route-block", None),
         "rt3": ("route-step-page", "rt3", 1260, "route-block", None),
         "rt4": ("route-graph", "rt4", 1260, "graph-focus-tree", None),
         # #710: the dashboards' tab Activity: each process on top, what holds now, the lines.
         "a710": ("710-activity-tab", "a710", 1260, "ee-activity-rows", None),
         # #711: the newest Activity line on an issue whose crews cannot take it, on one no scope covers,
         # and on a merge request the merger holds; each links to the tab filtered to it.
         "i711": ("711-issue-page-waiting", "i711", 1260, "ee-item-activity", None),
         "i711n": ("711-issue-page-no-crew", "i711n", 1260, "ee-item-activity", None),
         "m711": ("711-merge-request-page-line", "m711", 1260, "ee-item-activity", None),
         # #711: the tab Activity on the same answer: the "Setup checks" card, its lines and its filter.
         "a711": ("711-activity-tab-setup-checks", "a711", 1260, "ee-activity-rows", None),
         # #711: the issue page when the Activity log cannot be read: the line says so, with "Try again".
         "i711f": ("711-issue-page-activity-unreadable", "i711f", 1260, "ee-item-activity-failed", None),
         # #494: the issue list with "Needs you" picked: the issues of the route rows, each with its chip.
         "rt5": ("494-issues-needs-you", "rt5", 1260, "ee-needs-you-chip", '[data-testid="ee-filter-issues-needs_you"]'),
         # #540: the triage crew's row says why its last wake read no instructions.
         "cr540": ("540-triage-crew-row-not-read", "cr540", 1260, "crew-row-c_tri", None),
         # #568: Wake now on the triage crew's page, refused: triage off for the repository, no triager account.
         "w568off": ("568-wake-now-triage-off", "w568off", 1260, "crew-wake-now", '[data-testid="crew-wake-now"]'),
         "w568acct": ("568-wake-now-no-triager-account", "w568acct", 1260, "crew-wake-now", '[data-testid="crew-wake-now"]'),
         # #535: the roster with a crew whose scope factory.yml leaves partly out.
         "cr535": ("535-crew-scope-outside-factory", "cr535", 1260, "crew-row-scope-problem-c_vega", None),
         # #573: the triager's row with the gateway's note, and Vega's "Fix scope" opened.
         "cr573": ("573-triager-scope-narrowed", "cr573", 1260, "crew-row-scope-note-c_tri", None),
         "cr573b": ("573b-fix-scope-open", "cr573", 1260, "crew-scope-fix-panel-c_vega", '[data-testid="crew-scope-fix-c_vega"]'),
         "crewnew": ("crew-new-auto-merge-off", "8", 1220, "crew-editor", '[data-testid="ee-repo-add-crew"]'),
         # #536: the new crew's Works switch, on by default, first of the switches.
         "crew536": ("536-crew-new-works-on", "8", 1220, "crew-editor", '[data-testid="ee-repo-add-crew"]'),
         # #687: the new crew's Works switch while "Merges here" is off (off, with its line), and once it is on.
         "c687off": ("687-crew-new-works-off-before-live", "c687off", 1220, "crew-editor-works-note", '[data-testid="ee-repo-add-crew"]'),
         "c687on": ("687-crew-new-works-on-when-live", "c687on", 1220, "crew-editor", '[data-testid="ee-repo-add-crew"]'),
         # View 10 of the mockup in its two narrow windows (`10c`, `10d`).
         "d10c": ("iss-10c-steps-done-narrow", "d10", 760, "ee-design-parts", "text=Offline mode for the cart"),
         "d10d": ("iss-10d-steps-done-380px", "d10", 380, "ee-design-progress", "text=Offline mode for the cart"),
         # #602: the general settings with the line for how often this gateway looks for a release, and the
         # page on a gateway without it (no such line: its ready mark is the Refresh section's last row).
         "s602": ("602-release-look", "s602", 1220, "release-look", None),
         "s602-before": ("602-release-look-before", "s602-before", 1220, "text=List refresh", None),
         # #659: the merge request page with a picture and a log file; its links open the code host.
         "u659": ("659-mr-attachments", "u659", 1260, "ee-upload-link", None)}
# What a page view scrolls to before its picture (the dialog is taller than the window).
PAGE_SCROLL = {"crewnew": '[data-testid="crew-editor-auto-merge"]', "crew536": '[data-testid="crew-editor-works"]',
               "c687off": '[data-testid="crew-editor-works"]', "c687on": '[data-testid="crew-editor-works"]'}
# #659: the views with GitLab attachments. On each, no link a person can click points at the
# gateway's route, which only draws the pictures (`<img src>`); the shot fails otherwise.
ATTACHMENTS = {"u37", "u659"}
ROUTE = "/api/apps/issue-radar-ee/upload"


def _png(width=480, height=260):
    """A plain picture (a grey card with a frame), for the route to answer with."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(
        b"\x00" + b"".join(b"\x5a\x64\x78" if x < 4 or y < 4 or x >= width - 4 or y >= height - 4 else b"\xec\xf0\xf6"
                            for x in range(width))
        for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def serve_picture(page, view):
    """On the attachment views the route answers the picture, as the gateway does."""
    if view in ATTACHMENTS:
        body = _png()
        page.route(f"**{ROUTE}?*", lambda route: route.fulfill(status=200, content_type="image/png", body=body))


def no_route_links(page, view):
    if view not in ATTACHMENTS:
        return
    page.wait_for_selector('[data-testid="ee-upload-link"]', timeout=30_000)
    bad = page.eval_on_selector_all(f'a[href^="{ROUTE}"]', "els => els.map(e => e.getAttribute('href'))")
    if bad:
        raise SystemExit(f"{view}: a link points at the gateway's upload route: {bad}")


# #651: the notice of v0.5.0 in the app's frame, closed and with "What changed" opened, at 1440 and at
# 390 wide: above the Overview (r651) and above an issue's page (r651i, ready when the issue is drawn).
NOTICE = {"r651": ("651-notice-overview", "ee-on-its-own"), "r651i": ("651-notice-issue-page", "ee-issue-question"),
          # A note cut at its size limit: opened and scrolled to its last line, which links to the release.
          "r651c": ("651-notice-cut", "ee-on-its-own")}
base, out = sys.argv[1].rstrip("/"), Path(sys.argv[2])
views = sys.argv[3:] or [*NAMES, *ISSUES, *PAGES, *NOTICE]
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for view in views:
        if view in NOTICE:
            name, ready = NOTICE[view]
            for theme in ("light", "dark"):
                for width in (1440, 390):
                    page = browser.new_page(viewport={"width": width, "height": 900 if width > 400 else 844})
                    page.goto(f"{base}/ee-shots.html?view={view}&theme={theme}")
                    page.wait_for_selector('[data-testid="ee-release-offered"]', timeout=180_000)
                    if width > 400:
                        page.wait_for_selector(f'[data-testid="{ready}"]', timeout=180_000)
                    page.wait_for_timeout(1500)
                    page.screenshot(path=str(out / f"{name}-closed-{width}-{theme}.png"))
                    page.click('[data-testid="ee-release-fold"]')
                    page.wait_for_selector('[data-testid="ee-release-changed"] h3', timeout=30_000)
                    page.wait_for_timeout(800)
                    if view == "r651c":
                        page.eval_on_selector('[data-testid="ee-release-goes-on"]', "el => el.scrollIntoView({block: 'end'})")
                        page.wait_for_timeout(300)
                    page.screenshot(path=str(out / f"{name}-open-{width}-{theme}.png"))
                    page.close()
            continue
        if view in PAGES:
            name, page_view, width, testid, click = PAGES[view]
            for theme in ("light", "dark"):
                page = browser.new_page(viewport={"width": width, "height": 1150 if view.startswith("rt") else 960})
                serve_picture(page, view)
                page.goto(f"{base}/ee-shots.html?view={page_view}&theme={theme}")
                if click:
                    page.click(click, timeout=180_000)
                page.wait_for_selector(testid if testid.startswith("text=") else f'[data-testid="{testid}"]', timeout=180_000)
                page.wait_for_timeout(1500)
                no_route_links(page, view)
                if view in PAGE_SCROLL:
                    page.eval_on_selector(PAGE_SCROLL[view], "el => el.scrollIntoView({block: 'center'})")
                    page.wait_for_timeout(300)
                page.screenshot(path=str(out / f"{name}-{theme}.png"))
                page.close()
            continue
        name, page_view, scroll_to = ISSUES.get(view, (NAMES.get(view, view), view, None))
        ready = ('[aria-label="Close the connect dialog"]' if view in ("f80", "c389", "c679g", "c679n", "c679u", "c679k")  # #80: no repository, the dialog comes first
                 else '[data-testid="ee-on-its-own"]' if view in ISSUES else '[data-testid="ee-design-parts"]' if view in HANDED else '[data-testid="ee-design-card"]' if view in DESIGN
                 else '[data-linked="accounts"]' if view.startswith("l79") else '[data-testid="ee-repo-setup"]')
        for theme in ("light", "dark"):
            accounts = view.startswith("acc")
            # The design views use the window of the issues mockup.
            size = {"width": 1260, "height": 960} if view in DESIGN else {
                "width": 1220, "height": 1500 if view in ("accx", "f711", "f711z") else 1250 if accounts else 1000 if view in ("c1", "c1f", "c2", "c2n", "c2k", "c3", "c4", "586-desktop", "586-checking", "586-header", "c679g", "c679n", "c679u", "c679k", "c679r") else 800}
            page = browser.new_page(viewport=size, device_scale_factor=2 if view in ZOOM else 1)
            serve_picture(page, view)
            page.goto(f"{base}/ee-shots.html?view={page_view}&theme={theme}"
                      + ("&runs=northwind-storefront.merger" if view == "539-runs" else ""))
            if view == "539-runs":
                page.wait_for_selector('[data-testid="ee-step-runs-northwind-storefront-merger"]', timeout=180_000)
                page.wait_for_timeout(800)
                page.locator('[data-testid="ee-setup-steps"]').screenshot(path=str(out / f"{NAMES[view]}-{theme}.png"))
                page.close()
                continue
            if view.startswith("mt-"):
                # #496: the block "Merging and triage" alone; on an added gateway before and after a token is pasted.
                page.wait_for_selector('[data-testid="ee-merge-triage-merger-row"]', timeout=180_000)
                page.wait_for_timeout(800)
                block = page.locator('[data-testid="ee-merge-triage"]')
                block.scroll_into_view_if_needed()
                if view == "mt-both":
                    block.screenshot(path=str(out / f"496-merge-triage-both-set-{theme}.png"))
                elif view == "mt-708n":
                    # #708: the plan is being read after Merges here; Triages here could make no crew.
                    page.click('[data-testid="ee-merge-triage-merger-switch"]')
                    page.locator('[role="dialog"] button:has-text("Merge here")').click()
                    page.wait_for_selector('[data-testid="ee-merge-triage-merger-needs-yes"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    page.locator('[data-testid="ee-merge-triage-merger-row"]').screenshot(path=str(out / f"708-merges-here-reading-{theme}.png"))
                    page.click('[data-testid="ee-merge-triage-triager-switch"]')
                    page.locator('[role="dialog"] button:has-text("Triage here")').click()
                    page.wait_for_selector('[data-testid="ee-merge-triage-triager-triage-crew"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    page.locator('[data-testid="ee-merge-triage-triager-row"]').screenshot(path=str(out / f"708-triages-here-no-crew-{theme}.png"))
                elif view == "mt-708":
                    # #708: both off; Merges here opens the factory's merger plan, Triages here makes the crew.
                    block.screenshot(path=str(out / f"708-switches-off-{theme}.png"))
                    page.click('[data-testid="ee-merge-triage-merger-switch"]')
                    page.locator('[role="dialog"] button:has-text("Merge here")').click()
                    page.wait_for_selector('[data-testid="ee-factory-merger-plan"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    page.locator('[data-testid="ee-merge-triage-merger-row"]').screenshot(path=str(out / f"708-merges-here-plan-{theme}.png"))
                    page.click('[data-testid="ee-merge-triage-triager-switch"]')
                    page.locator('[role="dialog"] button:has-text("Triage here")').click()
                    page.wait_for_selector('[data-testid="ee-merge-triage-triager-triage-crew"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    page.locator('[data-testid="ee-merge-triage-triager-row"]').screenshot(path=str(out / f"708-triages-here-crew-{theme}.png"))
                elif view == "mt-517":
                    # #517: three rows on an added gateway; "Create" in the app account's row, then the merger's and the triager's.
                    block.screenshot(path=str(out / f"517-three-rows-added-before-{theme}.png"))
                    page.click('[data-testid="ee-merge-triage-automation-create"]')
                    page.wait_for_selector('[data-testid="ee-merge-triage-automation-rotate"]', timeout=60_000)
                    page.click('[data-testid="ee-merge-triage-merger-create"]')
                    page.wait_for_selector('[data-testid="ee-merge-triage-merger-rotate"]', timeout=60_000)
                    page.click('[data-testid="ee-merge-triage-triager-create"]')
                    page.wait_for_selector('[data-testid="ee-merge-triage-triager-rotate"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    block.screenshot(path=str(out / f"517-three-rows-added-after-create-{theme}.png"))
                    # The switched-off line under a merger and a triager made with "Create", close up.
                    page.locator('[data-testid="ee-merge-triage-triager-row"]').screenshot(path=str(out / f"517-triager-off-after-create-{theme}.png"))
                    # The two questions, in the host's dialog: turning the merger on, then Rotate.
                    page.click('[data-testid="ee-merge-triage-merger-switch"]')
                    page.wait_for_selector('[role="dialog"]', timeout=60_000)
                    page.wait_for_timeout(600)
                    page.locator('[role="dialog"]').screenshot(path=str(out / f"517-ask-switch-on-{theme}.png"))
                    page.locator('[role="dialog"] button:has-text("Cancel")').click()
                    page.wait_for_selector('[role="dialog"]', state="detached", timeout=60_000)
                    page.click('[data-testid="ee-merge-triage-triager-switch"]')
                    page.wait_for_selector('[role="dialog"]', timeout=60_000)
                    page.wait_for_timeout(600)
                    page.locator('[role="dialog"]').screenshot(path=str(out / f"517-ask-triage-on-{theme}.png"))
                    page.locator('[role="dialog"] button:has-text("Cancel")').click()
                    page.wait_for_selector('[role="dialog"]', state="detached", timeout=60_000)
                    page.click('[data-testid="ee-merge-triage-automation-rotate"]')
                    page.wait_for_selector('[role="dialog"]', timeout=60_000)
                    page.wait_for_timeout(600)
                    page.locator('[role="dialog"]').screenshot(path=str(out / f"517-ask-rotate-{theme}.png"))
                    # A yes: the row says it was rotated (its expiry date may read the same).
                    page.locator('[role="dialog"] button:has-text("Rotate")').click()
                    page.wait_for_selector('[data-testid="ee-merge-triage-automation-rotated"]', timeout=60_000)
                    page.wait_for_timeout(600)
                    page.locator('[data-testid="ee-merge-triage-automation-row"]').screenshot(path=str(out / f"517-r4-rotated-{theme}.png"))
                else:
                    block.screenshot(path=str(out / f"496-merge-triage-added-before-{theme}.png"))
                    page.fill('[data-testid="ee-merge-triage-merger-paste"]', "glpat-example-not-a-token")
                    page.click('[data-testid="ee-merge-triage-merger-save"]')
                    page.wait_for_selector('[data-testid="ee-merge-triage-merger-row"][data-held="yes"]', timeout=60_000)
                    page.wait_for_timeout(800)
                    block.screenshot(path=str(out / f"496-merge-triage-added-after-{theme}.png"))
                page.close()
                continue
            if view in ("538", "708-check"):
                page.wait_for_selector('[data-testid="ee-setup-check-warnings"]', timeout=180_000)
                page.wait_for_timeout(1000)
                page.locator('[data-testid="ee-setup-check"]').screenshot(path=str(out / f"{NAMES[view]}-{theme}.png"))
                page.close()
                continue
            if view == "688":
                page.wait_for_selector('[data-testid="ee-setup-github-apps"]', timeout=180_000)
                page.wait_for_selector('[data-testid="ee-setup-check-warnings"]', timeout=60_000)
                page.wait_for_timeout(1000)
                page.locator('[data-testid="ee-setup-check"]').screenshot(path=str(out / f"688-check-warnings-github-{theme}.png"))
                page.locator('[data-testid="ee-setup-roles"]').screenshot(path=str(out / f"688-step4-github-{theme}.png"))
                page.close()
                continue
            if view.startswith("518-"):
                page.wait_for_selector('[data-testid="ee-gateway"]', timeout=180_000)
                page.wait_for_timeout(1000)
                page.locator('[data-testid="ee-setup-check"]').screenshot(path=str(out / f"{NAMES[view]}-{theme}.png"))
                page.close()
                continue
            if view.startswith("48-"):
                # The setup page: open every role's how-to, then one picture of the role cards.
                page.wait_for_selector('[data-testid="ee-role-merger"]', timeout=180_000)
                for role in SETUP_ROLES:
                    page.click(f'[data-testid="ee-role-{role}-howto-open"]')
                page.wait_for_timeout(1000)
                first, last = (page.locator(f'[data-testid="ee-role-{r}"]').bounding_box() for r in (SETUP_ROLES[0], SETUP_ROLES[-1]))
                page.set_viewport_size({"width": 1220, "height": int(last["y"] + last["height"] - first["y"]) + 80})
                page.locator(f'[data-testid="ee-role-{SETUP_ROLES[0]}"]').scroll_into_view_if_needed()
                page.wait_for_timeout(500)
                page.screenshot(path=str(out / f"{NAMES[view]}-{theme}.png"))
                page.close()
                continue
            page.wait_for_selector('[data-testid="ee-accounts-host-github.com"]' if accounts else ready, timeout=180_000)
            if scroll_to:
                page.eval_on_selector(scroll_to, "el => el.scrollIntoView({block: 'start'})")
            page.wait_for_timeout(1500)
            no_route_links(page, view)
            if view in OPEN_FIRST:
                page.click(OPEN_FIRST[view][0])
                page.wait_for_selector(OPEN_FIRST[view][1], timeout=30_000)
            for field, text in FILL.get(view, []):
                page.fill(field, text)
                page.wait_for_timeout(1200)  # the preview follows the address after a pause
            if view in SHOW_AFTER_FILL:
                page.wait_for_selector(SHOW_AFTER_FILL[view], timeout=30_000)
                page.eval_on_selector(SHOW_AFTER_FILL[view], "el => el.scrollIntoView({block: 'end'})")
                page.wait_for_timeout(300)
            if view in CLICK:
                page.click(CLICK[view][0])
                page.wait_for_selector(CLICK[view][1], timeout=30_000)
                page.wait_for_timeout(500)
            for click, shown, *at in STEPS.get(view, []):
                page.click(click, **({"position": at[0]} if at else {}))
                page.wait_for_selector(shown, timeout=30_000)
                page.wait_for_timeout(300)
            if view == "sf708on":
                page.locator('[data-testid="ee-repo-line-merging"]').screenshot(path=str(out / f"{name}-{theme}.png"))
            elif view in CROP:
                page.locator(CROP[view]).screenshot(path=str(out / f"{name}-{theme}.png"))
            else:
                page.screenshot(path=str(out / f"{name}-{theme}.png"))
            page.close()
    browser.close()

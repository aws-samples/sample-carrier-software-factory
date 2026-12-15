"""The person's browser of the life-cycle trial (docs/designs/lifecycle-stand.md, step 6).

Run: python3 -m pytest tests/install/test_trial_browser.py

`testenv/trial/trial-browser.py` against a loopback fake gateway (a dashboard with a chat, the
accounts link, EE's GitHub pass routes and its form page) and a loopback fake github.com built
from `testenv/trial/fixtures/github/`, with a `2fa` stub. Then `leakscan.py` over everything the
command printed and kept. The browser tests need Playwright's Chromium and skip without it, as in
the CI job; the crew runs them on its own machine. The usage tests need nothing.
"""

from __future__ import annotations

import html
import http.cookies
import http.server
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

import pytest

EE = Path(__file__).resolve().parents[2]
TRIAL = EE / "testenv" / "trial"
SCRIPT = TRIAL / "trial-browser.py"
FIX = TRIAL / "fixtures" / "github"
LEAKSCAN = EE / "testenv" / "e2e" / "leakscan.py"
sys.path[:0] = [str(TRIAL)]
import made  # noqa: E402

DASH_TOKEN = "dash-one-use-0123456789abcdef"
OPERATOR = "glpat-Operator0123456789xy"
GH_LOGIN = "trial-person"
GH_PASSWORD = 'pw "with" quotes/0123'
GH_TOKEN = "ghp_PersonToken0123456789abcdef"
CODE = "424242"
OWNER, REPO = "trial-person", "trial-x1"
ROLES = ("automation", "triager", "merger")


def _chromium() -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as p:
            p.chromium.launch(headless=True).close()
        return True
    except Exception:  # noqa: BLE001 - no browser installed
        return False


needs_browser = pytest.mark.skipif(not _chromium(), reason="Playwright's Chromium is not installed")


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------- the fake gateway

#: The core's first-run tour (#276, items 3 and 4): a fresh browser is sent to Schedule.
TOUR = "if (localStorage.getItem('mc-onboarded') === null) location.replace('/schedule')\n"

DASHBOARD = """<!doctype html><html><head><meta charset="utf-8"><title>Kiro Crew</title></head><body>
<div id="msgs"></div>
<div data-composer-input contenteditable="true" style="min-height:2em;border:1px solid"></div>
<script>
if (localStorage.getItem('mc-onboarded') === null) location.replace('/schedule')
const msgs = document.getElementById('msgs')
const box = document.querySelector('[data-composer-input]')
const saved = JSON.parse(localStorage.getItem('chat') || '[]')
function show(role, text) {
  const d = document.createElement('div'); d.dataset.role = role
  const b = document.createElement('div'); b.className = 'message-bubble'; b.textContent = text
  d.appendChild(b); msgs.appendChild(d); return b
}
function card(b) {
  for (const name of ['Approve', 'Not now']) {
    const k = document.createElement('button'); k.textContent = name
    k.addEventListener('click', () => fetch('/fixture/pressed?b=' + encodeURIComponent(name)))
    b.parentNode.appendChild(k) }
}
function codeAnswer(b) {
  b.innerHTML = '<p>Run this:</p><div class="code-block"><div><span>code</span><button aria-label="Copy"></button></div>'
    + '<div class="pierre-surface"><diffs-container></diffs-container></div></div><p>Then tell me.</p>'
  const sr = b.querySelector('diffs-container').attachShadow({mode: 'open'})
  sr.innerHTML = '<pre><code><div data-column-number="1">1</div><div data-line="1">bash install.sh check</div>'
    + '<div data-column-number="2">2</div><div data-line="2">echo done</div></code></pre>'
}
// #303 item 6: an agent's turn that asks card after card, each after the last was pressed, and
// stays busy until the third is pressed.
function threeCards(n) {
  const b = show('assistant', 'Run step ' + n + '?')
  const k = document.createElement('button'); k.textContent = 'Allow once'
  k.addEventListener('click', () => { k.disabled = true
    fetch('/fixture/pressed?b=' + encodeURIComponent('Allow once ' + n))
    let stop = document.querySelector('[data-testid=stop-button-pulsing]')
    if (!stop) { stop = document.createElement('button'); stop.dataset.testid = 'stop-button-pulsing'; stop.textContent = 'Stop'; document.body.appendChild(stop) }
    setTimeout(() => { if (n < 3) threeCards(n + 1); else { show('assistant', 'done'); setTimeout(() => stop.remove(), 800) } }, 700) })
  b.parentNode.appendChild(k)
}
for (const [r, t] of saved) { if (t === '__cards__') { threeCards(1); continue } const b = show(r, t === '__code__' ? '' : t); if (t === 'Approve this?') card(b); if (t === '__code__') codeAnswer(b) }
box.addEventListener('keydown', (e) => {
  if (e.key !== 'Enter') return
  e.preventDefault()
  const said = box.textContent; box.textContent = ''
  show('user', said); saved.push(['user', said])
  const stop = document.createElement('button'); stop.dataset.testid = 'stop-button-pulsing'; stop.textContent = 'Stop'
  document.body.appendChild(stop)
  setTimeout(() => {
    if (said.startsWith('three cards')) {
      threeCards(1); stop.remove(); saved.push(['assistant', '__cards__']); localStorage.setItem('chat', JSON.stringify(saved))
      return }
    if (said.startsWith('code')) {
      // A code block as the chat draws it (#303 item 5): a header with the label "code" and the
      // code in the shadow root of the diffs viewer, one [data-line] per line.
      codeAnswer(show('assistant', ''))
      stop.remove(); saved.push(['assistant', '__code__']); localStorage.setItem('chat', JSON.stringify(saved))
      return }
    if (said.startsWith('long')) {
      // #464: the chat keeps only a window of messages in the page. A long answer (the Triage
      // plan) pushes the oldest ones out, so the page holds no more assistant messages than
      // before the say: only the last three messages stay.
      const b = show('assistant', 'Plan: ')
      setTimeout(() => { b.textContent = 'Plan: ' + 'apply this line of the plan. '.repeat(80)
        while (msgs.children.length > 3) msgs.removeChild(msgs.firstChild)
        setTimeout(() => stop.remove(), 1500) }, 1500)
      return }
    if (said.startsWith('card')) {
      card(show('assistant', 'Approve this?'))
      stop.remove(); saved.push(['assistant', 'Approve this?']); localStorage.setItem('chat', JSON.stringify(saved))
      return }
    const b = show('assistant', 'po')
    setTimeout(() => { b.textContent = 'pong'; setTimeout(() => {
      stop.remove(); saved.push(['assistant', 'pong']); localStorage.setItem('chat', JSON.stringify(saved)) }, 1500) }, 1500)
  }, 800)
})
</script></body></html>"""

GITLAB_PAGE = """<!doctype html><html><body><h1>Accounts of {repo}</h1>
<button data-testid="ee-repo-create-accounts" id="go">Create the accounts for me</button>
<div data-testid="ee-create-rows">{rows}</div>
<script>
document.getElementById('go').addEventListener('click', async () => {
  const rows = document.querySelectorAll('[data-testid^="ee-create-row-"]')
  for (const r of rows) r.dataset.state = 'creating'
  await fetch('/api/apps/issue-radar-ee/accounts/create', {method: 'POST'})
  // {vanish}: the block draws the done accounts line without its rows (RepoSetupBlock.tsx), and
  // a row may still read "creating" when it goes.
  setTimeout(() => { document.getElementById('go').remove()
    if ({vanish}) document.querySelector('[data-testid="ee-create-rows"]').remove()
    else for (const r of rows) r.dataset.state = 'done' }, 1200)
})
</script></body></html>"""

GITHUB_PAGE = """<!doctype html><html><body><h1>Accounts of {repo}</h1>
<button data-testid="ee-gh-start" id="go">Create the GitHub Apps</button>
<div id="rows"></div>
<script>
document.getElementById('go').addEventListener('click', () => {
  const tab = window.open('', '_blank')
  fetch('/api/apps/issue-radar-ee/accounts/github/pass', {method: 'POST'}).then(() => {
    tab.location.replace('/api/apps/issue-radar-ee/accounts/github/form?binding=b1') })
})
</script></body></html>"""

# "Use the factory's merger" as FactoryMerger.tsx draws it: the button, the plan with "Change it",
# then "Read the plan again" once changed; the preview's address is after `#`.
MERGER_PAGE = """<!doctype html><html><body><h1>Settings · Repository</h1><div id="block"></div>
<div id="loading">Loading Issue Radar EE...</div>
<script>
if (location.hash !== '#/stuck') setTimeout(() => document.getElementById('loading').remove(), 1500)
// #303 item 7: the Setup page draws its own mark a while after the loading frame went; `moves`
// goes on to another page after it.
if (location.hash.startsWith('#/setup') && !location.hash.includes('never')) setTimeout(() => {
  document.body.insertAdjacentHTML('beforeend', '<div data-testid="ee-setup-page">Setup</div>')
  if (location.hash.includes('moves')) location.hash = '#/issues' }, 2500)
fetch('/fixture/seen?h=' + encodeURIComponent(location.hash))
const connectDialog = () => {
  document.body.insertAdjacentHTML('beforeend', `<div role="dialog" aria-label="Connect a repository">
    <label for="ee-connect-url">Repository address</label><input id="ee-connect-url">
    <label for="ee-connect-token">Your access token</label><input id="ee-connect-token" type="password">
    <button id="c" disabled>Connect</button></div>`)
  const u = document.getElementById('ee-connect-url'), t = document.getElementById('ee-connect-token')
  const c = document.getElementById('c')
  // A GitLab address the gateway does not allow yet (#303 item 3): "Allow this address" first.
  let allowed = !NEEDS_ALLOW
  const ready = () => { c.disabled = !(u.value && t.value && allowed) }
  for (const x of [u, t]) x.addEventListener('input', () => {
    ready()
    if (!allowed && u.value && !document.getElementById('allow')) {
      const a = document.createElement('button'); a.id = 'allow'; a.textContent = 'Allow this address'
      a.addEventListener('click', () => fetch('/fixture/allowed', {method: 'POST'}).then(() => { allowed = true; a.remove(); ready() }))
      document.querySelector('[role=dialog]').insertBefore(a, c) } })
  c.addEventListener('click', () => fetch('/api/apps/issue-radar-ee/bindings', {method: 'POST',
    body: JSON.stringify({url: u.value, token: t.value})}).then(() => document.querySelector('[role=dialog]').remove()))
}
// #454 item 3: a factory gateway shows "Start the factory" at #/connect; the dialog is behind a link.
if (location.hash === '#/connect' && FACTORY_CHOICE) {
  document.body.insertAdjacentHTML('beforeend', `<div data-testid="ee-shell-choice"><h1>Start the factory</h1>
    <button data-testid="ee-choice-start">New product on the factory</button>
    <button data-testid="ee-choice-connect">Connect a repository</button></div>`)
  document.querySelector('[data-testid=ee-choice-connect]').addEventListener('click', () => {
    document.querySelector('[data-testid=ee-shell-choice]').remove(); connectDialog() })
} else if (location.hash === '#/connect') {
  connectDialog()
} else if (location.hash.startsWith('#/settings/repo?repo=')) {
  // #454 items 4 and 5: the Setup page's approvers field and "Add a crew" with the crew editor.
  // The Crews line as RepoSetupBlock.tsx draws it (`ee-repo-line-crews`, its data-state).
  // CREWS_LINE "todo": no crew yet, "Add a crew" on the open line. #491 "done": the line done,
  // "Add a crew" only after its "Change". #509 "open": a crew without an account keeps the line
  // open with only "Create its account" (after go-live, a crew added before it); "paste": open
  // with only the paste field; "none": no line at all.
  const said = (b) => fetch('/fixture/pressed?b=' + encodeURIComponent(b))
  document.body.insertAdjacentHTML('beforeend', `<div id="appr"><label for="ee-repo-approvers">People whose approval counts</label>
    <input id="ee-repo-approvers"><button data-testid="ee-repo-approvers-save">Save</button></div>`)
  let line = null
  const drawLine = (state, inner) => { if (!line) { line = document.createElement('li'); line.dataset.testid = 'ee-repo-line-crews'
    document.body.appendChild(line) } line.dataset.state = state; line.innerHTML = inner }
  const addCrew = () => line.insertAdjacentHTML('beforeend', '<button data-testid="ee-repo-add-crew">Add a crew</button>')
  const lineDone = () => {
    drawLine('done', '<div>Crews: Andromeda <button data-testid="ee-repo-toggle-crews" aria-expanded="false">Change</button></div>')
    const t = line.querySelector('[data-testid=ee-repo-toggle-crews]')
    t.addEventListener('click', () => { const open = t.getAttribute('aria-expanded') !== 'true'
      t.setAttribute('aria-expanded', String(open)); t.textContent = open ? 'Hide' : 'Change'; said('crews-change')
      if (open) setTimeout(() => { addCrew(); hookCrew() }, 800)
      else line.querySelector('[data-testid=ee-repo-add-crew]')?.remove() })
  }
  const lineCreate = (who) => {
    drawLine('todo', `<div>Crews</div><div>A crew without an account of its own cannot start.</div>
      <button data-testid="ee-repo-create-crew-accounts">Create its account</button>`)
    const b = line.querySelector('[data-testid=ee-repo-create-crew-accounts]')
    b.addEventListener('click', () => { b.disabled = true; b.textContent = 'Creating…'
      said('crew-accounts:' + who).then(() => { if (!CREW_RUN_FAILS) setTimeout(lineDone, 1200) }) })
  }
  if (CREWS_LINE === 'todo') { drawLine('todo', '<div>Crews</div><div>This repository has none yet.</div>'); addCrew() }
  if (CREWS_LINE === 'done') lineDone()
  if (CREWS_LINE === 'open') lineCreate('Altair')
  if (CREWS_LINE === 'paste') drawLine('todo', `<div>Crews</div><div>A crew without an account of its own cannot start.</div>
    <label for="ee-paste">Crew Altair</label><input id="ee-paste">`)
  // #509: the editor closed: the page makes the new crew's account (closeCrewEditor), or shows why not.
  const afterCrew = (who) => {
    if (!line) return
    if (CREW_ACCOUNT_MODE === 'button') { lineCreate(who); return }
    if (CREW_ACCOUNT_MODE === 'never') { drawLine('todo', `<div>Crews</div><div>A crew without an account of its own cannot start.</div>
      <label for="ee-paste">Crew ${who}</label><input id="ee-paste">`); return }
    // The run's button stays, disabled, as "Creating…" while it makes the account (createButton).
    drawLine('todo', `<div>Crews</div><div>A crew without an account of its own cannot start.</div>
      <button data-testid="ee-repo-create-crew-accounts" disabled>Creating…</button>`)
    if (CREW_ACCOUNT_MODE === 'failed') { setTimeout(() => line.insertAdjacentHTML('beforeend',
      '<div role="alert" data-testid="ee-create-failure">GitLab refused the token: 403 Forbidden</div>'), 1000); return }
    if (CREW_ACCOUNT_MODE === 'auto') setTimeout(() => { said('crew-account:' + who); lineDone() }, 1500)
  }
  // #509: a failure box of the accounts line is not the crews' (OTHER_LINE_FAILED).
  if (OTHER_LINE_FAILED) document.body.insertAdjacentHTML('afterbegin', `<li data-testid="ee-repo-line-role_accounts" data-state="todo">
    <div data-testid="ee-create-cannot">Your account may not create project access tokens here.</div></li>`)
  // #509: the crews' create run fails after the press (CREW_RUN_FAILS).
  if (CREW_RUN_FAILS && CREWS_LINE === 'open') line.querySelector('[data-testid=ee-repo-create-crew-accounts]').addEventListener('click', () =>
    setTimeout(() => line.insertAdjacentHTML('beforeend', '<div data-testid="ee-create-forge-said">GitLab said: 403 Forbidden</div>'), 300))
  document.querySelector('[data-testid=ee-repo-approvers-save]').addEventListener('click', () => {
    const v = document.getElementById('ee-repo-approvers').value
    if (v.includes('nobody-here')) { document.getElementById('appr').insertAdjacentHTML('beforeend',
      '<div role=alert data-testid="ee-repo-approvers-invalid">No such user: nobody-here</div>'); return }
    said('approvers:' + location.hash.split('repo=')[1] + ':' + v).then(() => document.getElementById('appr').remove()) })
  const hookCrew = () => document.querySelector('[data-testid=ee-repo-add-crew]')?.addEventListener('click', () => {
    document.body.insertAdjacentHTML('beforeend', `<div role="dialog" aria-label="Create a new Crew"><h2>New Crew</h2>
      <label for="cn">Name</label><input id="cn"><button id="cc">Create Crew</button></div>`)
    document.getElementById('cc').addEventListener('click', () => { const who = document.getElementById('cn').value
      said('crew:' + who).then(() => { document.querySelector('[role=dialog]').remove(); afterCrew(who) }) }) })
  hookCrew()
} else if (location.hash.startsWith('#/overview/needs-you?repo=gitlab:stand.example:ee-trial/trial-1')) {
  // #491: the "Needs you" list as NeedsYouPanel.tsx draws it, a row of issue #12 with its
  // "Open a chat" (RouteChatButton.tsx). NEEDS_YOU "ok": the chat opens once the page made it;
  // "refused": the line under the button; "empty": no list at all.
  const said = (b) => fetch('/fixture/pressed?b=' + encodeURIComponent(b))
  if (NEEDS_YOU !== 'empty') {
    document.body.insertAdjacentHTML('beforeend', `<section data-testid="ee-needs-you"><div data-testid="ee-needs-you-group-answer">
      <div data-testid="ee-needs-you-row-answer" data-needs-ref="issue-12"><div>The page</div>
      <span><button data-testid="ee-row-route-chat-12">Open a chat</button></span></div></div></section>`)
    const b = document.querySelector('[data-testid=ee-row-route-chat-12]')
    b.addEventListener('click', () => { b.textContent = 'Opening…'
      said('row-chat-12').then(() => setTimeout(() => {
        if (NEEDS_YOU === 'refused') { b.textContent = 'Open a chat'; b.parentNode.insertAdjacentHTML('beforeend',
          '<span role="alert" data-testid="ee-row-route-chat-12-error">The chat could not be opened.</span>'); return }
        location.href = '/chat/route-12?sid=route' }, 1500)) })
  }
} else if (location.hash.startsWith('#/issues/7?repo=gitlab:stand.example:ee-trial/trial-1')) {
  // #457: the issue's design as DesignCard.tsx draws it. "none": "Design in chat", which opens
  // the chat once the page made it; "proposed": "Hand over to the factory", then the box of the
  // filed steps; "blocked": the button aria-disabled with its reason; "refused": the refusal;
  // "cut": a hand-over that stopped part of the way, its "Continue" and the line that says so.
  const said = (b) => fetch('/fixture/pressed?b=' + encodeURIComponent(b))
  const card = document.createElement('div'); card.dataset.testid = 'ee-design-card'; card.dataset.state = DESIGN_STATE
  document.body.appendChild(card)
  if (DESIGN_STATE === 'none') {
    card.innerHTML = '<button data-testid="ee-design-chat">Design in chat</button>'
    const b = card.querySelector('button')
    b.addEventListener('click', () => { b.textContent = 'Opening the chat…'
      said('design-chat').then(() => setTimeout(() => { location.href = '/chat/design-7?sid=design' }, 2000)) })
  } else {
    card.innerHTML = '<button data-testid="ee-design-handover">Hand over to the factory</button>'
    const b = card.querySelector('button')
    if (DESIGN_STATE === 'blocked') { b.setAttribute('aria-disabled', 'true')
      card.insertAdjacentHTML('beforeend', '<div data-testid="ee-design-why-not">The design changed since it was proposed.</div>') }
    b.addEventListener('click', () => { if (b.getAttribute('aria-disabled') === 'true') return
      b.setAttribute('aria-busy', 'true'); b.textContent = 'Handing over…'
      said('hand-over').then(() => setTimeout(() => {
        b.removeAttribute('aria-busy')
        if (DESIGN_STATE === 'refused') { card.insertAdjacentHTML('beforeend',
          '<div role="alert" data-testid="ee-design-error">The design on its branch changed.</div>'); return }
        if (DESIGN_STATE === 'cut') { b.textContent = 'Continue'; card.insertAdjacentHTML('beforeend',
          '<div role="status" data-testid="ee-design-unfinished">Some steps are not issues yet.</div>'); return }
        card.remove()
        document.body.insertAdjacentHTML('beforeend', '<div data-testid="ee-design-progress" data-state="handed_over">'
          + '<div>The crews build it</div><ol><li data-testid="ee-design-part-1">1 The page #8</li>'
          + '<li data-testid="ee-design-part-2">2 The greeting #9</li></ol></div>') }, 2500)) })
  }
} else {
const block = document.getElementById('block')
const btn = (id, text, fn) => { const b = document.createElement('button'); b.dataset.testid = id;
  b.textContent = text; b.addEventListener('click', fn); return b }
// While the plan is read the button stays, disabled, as "Reading…" (FactoryMerger.tsx).
const start = () => { block.innerHTML = ''; const b = btn('ee-factory-merger', 'Reading what would change…', () => {})
  b.disabled = true; block.appendChild(b)
  return new Promise((ok) => setTimeout(ok, 1500))
  .then(() => fetch('/api/apps/issue-radar-ee/bindings/b1/factory-merger', {method: 'POST', body: '{}'}))
  .then((r) => r.json()).then((plan) => {
    block.innerHTML = ''
    const p = document.createElement('div'); p.dataset.testid = 'ee-factory-merger-plan'
    p.innerHTML = '<div>This changes who decides what is merged in this repository.</div><pre>' + plan.text + '</pre>'
    const ap = btn('ee-factory-merger-apply', 'Change it', () => fetch('/api/apps/issue-radar-ee/bindings/b1/factory-merger',
      {method: 'POST', body: JSON.stringify({digest: plan.digest})}).then((r) => r.json()).then((res) => {
        ap.remove()
        if (res.applied) { setTimeout(() => block.remove(), 300); return }   // the line is done: the block goes
        p.firstChild.textContent = 'Not everything was changed, or a check after the change found a problem.'
        p.appendChild(btn('ee-factory-merger', 'Read the plan again', start)) }))
    p.appendChild(ap); block.appendChild(p) }) }
if (location.hash.startsWith('#/settings/repo/merger?repo=gitlab:stand.example:ee-trial/trial-1')) start()
else block.appendChild(btn('ee-factory-merger', "Use the factory's merger", start))
}
</script></body></html>"""

KEY_PAGE = """<!doctype html><html><body><h1>Settings · Secrets</h1>
<form method="post" action="/fixture/key"><label for="tok">Your GitLab token</label>
<input id="tok" name="tok" type="password"><button type="submit">Save</button></form></body></html>"""


class World:
    """What both fake servers know: the Apps, the person's session on github.com, what was typed."""

    def __init__(self):
        self.apps = {r: {"role": r, "name": f"Factory {r.title()} {OWNER}", "state": "todo"} for r in ROLES}
        self.signed_in = False
        self.typed: list[str] = []
        self.created = False
        self.manifest: dict | None = None
        self.gateway = ""
        self.github = ""
        self.deleted: list[str] = []
        self.sudo = False
        self.chats: list[str] = []
        self.merger_applied: list[str] = []
        self.merger_plans = 0
        self.merger_fails = False
        self.bindings = [f"{OWNER}/{REPO}", "grp/calc"]
        self.connected: list[tuple[str, str]] = []
        self.pressed: list[str] = []
        self.seen: list[str] = []
        self.schedule = 0
        self.secrets_visits = 0
        self.vanish = False
        self.needs_allow = False
        self.allowed = 0
        self.factory_choice = False
        self.moves_twice = 0
        self.design = "none"
        self.crews_line = "todo"
        # #509: how the new crew gets its account once the editor closed: "auto" (the page makes
        # it), "button" ("Create its account" to press), "never", "failed" (the failure box).
        self.crew_account = "auto"
        self.other_line_failed = False   # a failure box on the accounts line, not the Crews line
        self.crew_run_fails = False      # the Crews line's "Create its account" run fails
        # #523: the repository's crews as `GET /crews` answers, and the `PUT /crew` bodies. The
        # editor's "Create Crew" adds one with no scope and no prompt, as the product does.
        self.crews: list[dict] = []
        self.crew_puts: list[dict] = []
        self.needs_you = "ok"

    def slug(self, role: str) -> str:
        return f"factory-{role}-{OWNER}"


class Handler(http.server.BaseHTTPRequestHandler):
    world: World

    def log_message(self, *a):
        pass

    def _send(self, code: int, body: str = "", ctype: str = "text/html", headers: dict | None = None):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{ctype}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, where: str, cookie: str = ""):
        self._send(302, "", headers={"Location": where, **({"Set-Cookie": cookie} if cookie else {})})

    def _form(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode()).items()}

    def _cookie(self, name: str) -> str:
        c = http.cookies.SimpleCookie(self.headers.get("Cookie") or "")
        return c[name].value if name in c else ""


class GatewayHandler(Handler):
    def do_GET(self):
        w, u = self.world, urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/" and "token" in q:
            if q["token"] != DASH_TOKEN:
                return self._send(401, "bad token")
            return self._redirect("/", "s=signed; Path=/; HttpOnly")
        if self._cookie("s") != "signed" and not u.path.startswith("/fixture/"):
            return self._send(401, "sign in")
        if u.path == "/":
            return self._send(200, f"<p>Overview</p><script>{TOUR}</script>"
                                   '<button onclick="location.href=\'/chat/new-session?sid=product\'">'
                                   "New product on the factory</button>"
                                   # #450 item 2: as the dashboard, the chat opens once its session is
                                   # made, after the page went quiet
                                   '<button onclick="setTimeout(() => location.href=\'/chat/new-product-on-the-factory'
                                   '?sid=start\', 2500)">Start later</button>'
                                   '<button id="open">Open the dialog</button><script>'
                                   "document.getElementById('open').addEventListener('click', () => {"
                                   "document.body.insertAdjacentHTML('beforeend', '<div role=dialog aria-label=\"Add a crew\">"
                                   "<h2>New Crew</h2><label for=n>Name</label><input id=n><button id=sv>Save</button></div>');"
                                   "document.getElementById('sv').addEventListener('click', () => fetch("
                                   "'/fixture/pressed?b=saved:' + document.getElementById('n').value)) })</script>")
        if u.path == "/settings/secrets":
            # #442 item 4: as the dashboard did in #431's run, the first visit of this browser goes
            # on to the chat after the page went quiet; the next one stays.
            self.world.secrets_visits += 1
            return self._send(200, "<p>Secrets</p><button id=add>Add a secret</button><script>"
                                   "if (!sessionStorage.getItem('chatted')) { sessionStorage.setItem('chatted', '1');"
                                   " setTimeout(() => location.replace('/chat'), 1500) }"
                                   "document.getElementById('add').addEventListener('click', () => {"
                                   "document.body.insertAdjacentHTML('beforeend', '<div role=dialog aria-label=\"Add a secret\">"
                                   "<label for=sn>Name</label><input id=sn><label for=sv>Value</label>"
                                   "<input id=sv type=password><button id=ss>Save</button></div>');"
                                   "document.getElementById('ss').addEventListener('click', () => fetch("
                                   "'/fixture/pressed?b=secret:' + document.getElementById('sn').value + ':' +"
                                   " (document.getElementById('sv').value.length ? 'set' : 'empty'))) })</script>")
        if u.path == "/fixture/elsewhere-always":  # a page the gateway never shows: always the chat
            return self._redirect("/chat")
        if u.path == "/fixture/elsewhere-once":   # #454 item 6: the first open of the page (two
            self.world.moves_twice += 1          # visits: the dashboard tries twice) lands on the chat
            if self.world.moves_twice <= 2:
                return self._redirect("/chat")
            return self._send(200, '<div role=dialog aria-label="Repository"><label for=r>Branch</label><input id=r>'
                                   "<button id=go>Save</button></div><script>document.getElementById('go')"
                                   ".addEventListener('click', () => fetch('/fixture/pressed?b=branch:' +"
                                   " document.getElementById('r').value))</script>")
        if u.path == "/schedule":
            self.world.schedule += 1
            return self._send(200, "<p>Schedule</p>")
        if u.path == "/fixture/pressed":
            self.world.pressed.append(q.get("b", ""))
            if q.get("b", "").startswith("crew:"):
                self.world.crews.append({"id": f"c_{len(self.world.crews) + 1}", "name": q["b"][5:], "labels": [],
                                         "extra_prompt": "", "created_at": f"2026-11-29T13:{len(self.world.crews):02d}:00Z"})
            return self._send(200, "{}", "application/json")
        if u.path == "/fixture/moves-once":   # sends the first visit of this browser to Schedule
            return self._send(200, "<p>Asked page</p><script>if (!sessionStorage.getItem('moved')) {"
                                   "sessionStorage.setItem('moved', '1'); location.replace('/schedule') } "
                                   "else fetch('/fixture/seen?h=moves-landed')</script>")
        if u.path == "/fixture/seen":
            self.world.seen.append(q.get("h", ""))
            return self._send(200, "{}", "application/json")
        if u.path == "/chat":  # as the dashboard: a new chat each time
            return self._redirect(f"/chat/new-session?sid=chat-{len(self.world.chats) + 1}")
        if u.path.startswith("/chat/"):
            self.world.chats.append(self.path)
            if u.path == "/chat/new-product-on-the-factory":  # the start's chat opens with the agent's message
                return self._send(200, DASHBOARD.replace("<script>", "<script>localStorage.setItem('chat', "
                                                         "JSON.stringify([['assistant', 'Five questions first']]));", 1))
            return self._send(200, DASHBOARD)
        if u.path == "/apps/issue-radar-ee" and q.get("setup") == "accounts":
            if q.get("repo", "").startswith("grp/"):
                rows = "".join(f'<div data-testid="ee-create-row-{r}" data-state="todo">{r}</div>' for r in ROLES)
                return self._send(200, GITLAB_PAGE.replace("{rows}", rows).replace("{repo}", q["repo"])
                                  .replace("{vanish}", "true" if self.world.vanish else "false"))
            return self._send(200, GITHUB_PAGE.replace("{repo}", html.escape(q.get("repo", ""))))
        if u.path == "/apps/issue-radar-ee" and not q:
            return self._send(200, MERGER_PAGE.replace("NEEDS_ALLOW", "true" if self.world.needs_allow else "false")
                              .replace("FACTORY_CHOICE", "true" if self.world.factory_choice else "false")
                              .replace("DESIGN_STATE", json.dumps(self.world.design))
                              .replace("CREWS_LINE", json.dumps(self.world.crews_line))
                              .replace("CREW_ACCOUNT_MODE", json.dumps(self.world.crew_account))
                              .replace("OTHER_LINE_FAILED", json.dumps(self.world.other_line_failed))
                              .replace("CREW_RUN_FAILS", json.dumps(self.world.crew_run_fails))
                              .replace("NEEDS_YOU", json.dumps(self.world.needs_you)))
        if u.path == "/fixture/key":
            return self._send(200, KEY_PAGE)
        if u.path == "/fixture/shows-a-key":  # a gateway page that prints the person's token
            return self._send(200, f"<p>Your token: {OPERATOR}</p>")
        if u.path == "/fixture/plain":  # a key field that shows what is typed
            return self._send(200, KEY_PAGE.replace('type="password"', 'type="text"'))
        if u.path == "/fixture/away":  # a gateway address that sends the browser elsewhere
            return self._redirect(self.world.gateway.replace("127.0.0.1", "localhost") + "/fixture/key")
        if u.path == "/fixture/elsewhere":  # a form on the gateway that sends the key away
            return self._send(200, KEY_PAGE.replace('action="/fixture/key"', 'action="http://localhost:1/x"'))
        if u.path == "/api/apps/issue-radar-ee/bindings":
            return self._send(200, json.dumps({"bindings": [{"id": f"b{i + 1}", "project": b}
                                                            for i, b in enumerate(w.bindings)]}), "application/json")
        if u.path == "/api/apps/issue-radar-ee/crews":
            if (q.get("owner"), q.get("repo")) != ("grp", "calc"):
                return self._send(404, json.dumps({"code": "repo_not_connected"}), "application/json")
            return self._send(200, json.dumps({"crews": w.crews}), "application/json")
        if u.path == "/api/apps/issue-radar-ee/accounts/github/pass":
            apps = []
            for r, a in w.apps.items():
                row = dict(a)
                if a["state"] != "todo":
                    row["login"] = f"{w.slug(r)}[bot]"
                    row["install_url"] = f"https://github.com/apps/{w.slug(r)}/installations/new"
                apps.append(row)
            return self._send(200, json.dumps({"binding": "b1", "apps": apps}), "application/json")
        if u.path == "/api/apps/issue-radar-ee/accounts/github/form":
            r = next(r for r, a in w.apps.items() if a["state"] == "todo")
            man = json.dumps({"name": w.apps[r]["name"], "role": r,
                              "redirect_url": f"{w.gateway}/api/apps/issue-radar-ee/accounts/github/return"})
            return self._send(200, f'<form method="post" action="https://github.com/settings/apps/new?state=st-{r}">'
                                   f'<input type="hidden" name="manifest" value="{html.escape(man)}">'
                                   '<button type="submit">Continue on github.com</button></form>')
        if u.path == "/api/apps/issue-radar-ee/accounts/github/return":
            r = q["state"].removeprefix("st-")
            w.apps[r]["state"] = "waiting_install"
            return self._redirect(f"https://github.com/apps/{w.slug(r)}/installations/new")
        return self._send(404, "not here")

    def do_POST(self):
        if self._cookie("s") != "signed":
            return self._send(401, "sign in")
        if self.path == "/fixture/allowed":
            self.world.allowed += 1
            return self._send(200, "{}", "application/json")
        if self.path == "/fixture/key":
            self.world.typed.append(self._form().get("tok", ""))
            return self._send(200, "<p>Saved.</p>")
        if self.path == "/api/apps/issue-radar-ee/bindings":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            self.world.connected.append((body["url"], body["token"]))
            self.world.bindings.append(body["url"].split("/", 3)[3])
            return self._send(200, "{}", "application/json")
        if self.path == "/api/apps/issue-radar-ee/accounts/create":
            self.world.created = True
            return self._send(200, "{}", "application/json")
        if self.path == "/api/apps/issue-radar-ee/accounts/github/pass":
            return self._send(200, "{}", "application/json")
        if self.path == "/api/apps/issue-radar-ee/bindings/b1/factory-merger":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if "digest" in body:
                self.world.merger_applied.append(body["digest"])
                return self._send(200, json.dumps({"applied": not self.world.merger_fails}), "application/json")
            self.world.merger_plans += 1
            return self._send(200, json.dumps({"digest": "d1", "text": "update  steps  b1/merger  run: .kcfactory/factory-merger.py"}),
                              "application/json")
        return self._send(404, "not here")

    def do_PUT(self):
        if self._cookie("s") != "signed":
            return self._send(401, "sign in")
        if self.path == "/api/apps/issue-radar-ee/crew":
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            self.world.crew_puts.append(body)
            crew = next((c for c in self.world.crews if c["id"] == body.get("id")), None)
            if crew is None:
                return self._send(404, json.dumps({"code": "crew_not_found"}), "application/json")
            crew.update({k: v for k, v in body.items() if k in ("labels", "extra_prompt")})
            return self._send(200, json.dumps({"crew": crew}), "application/json")
        return self._send(404, "not here")


def page(fixture: str, **values) -> str:
    text = (FIX / fixture).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


class GithubHandler(Handler):
    def _need_session(self) -> bool:
        if self.world.signed_in:
            return False
        back = "/settings/apps/new/confirm" if self.command == "POST" else self.path
        self._redirect("/login?return_to=" + urllib.parse.quote(back))
        return True

    def do_GET(self):
        w, u = self.world, urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/login":
            return self._send(200, page("login.html", return_to=html.escape(q.get("return_to", "/"))))
        if u.path == "/sessions/two-factor/app":
            return self._send(200, page("two-factor.html", return_to=html.escape(q.get("return_to", "/"))))
        if u.path == "/sessions/sudo":
            return self._send(200, page("sudo.html", return_to=html.escape(q.get("return_to", "/"))))
        if self._need_session():
            return
        if u.path == "/settings/apps/new/confirm":
            m = w.manifest or {}
            return self._send(200, page("create-app.html", name=html.escape(m.get("name", "")), owner=OWNER,
                                        permissions="contents: read", manifest_id="m1"))
        m = re.fullmatch(r"/apps/([a-z0-9-]+)/installations/new", u.path)
        if m:
            role = m.group(1).split("-")[1]
            opts = f'<div role="option" data-repo="{REPO}">{OWNER}/{REPO}</div><div role="option" data-repo="other">{OWNER}/other</div>'
            return self._send(200, page("install.html", name=html.escape(w.apps[role]["name"]), owner=OWNER,
                                        slug=m.group(1), options=opts))
        m = re.fullmatch(r"/settings/apps/([a-z0-9-]+)/advanced", u.path)
        if m:
            role = m.group(1).split("-")[1]
            if role not in w.apps or m.group(1) in w.deleted:
                return self._send(404, "<h1>404</h1>")
            if not w.sudo:
                return self._redirect("/sessions/sudo?return_to=" + urllib.parse.quote(u.path))
            return self._send(200, page("advanced.html", name=html.escape(w.apps[role]["name"]), slug=m.group(1)))
        if u.path == "/settings/apps":
            return self._send(200, "<h1>GitHub Apps</h1>")
        if u.path.startswith("/settings/installations/"):
            return self._send(200, "<h1>Installed</h1>")
        return self._send(404, "<h1>404</h1>")

    def do_POST(self):
        w, u = self.world, urllib.parse.urlsplit(self.path)
        f = self._form()
        if u.path == "/session":
            if f.get("login") != GH_LOGIN or f.get("password") != GH_PASSWORD:
                return self._send(200, "<p>Incorrect username or password.</p>")
            return self._redirect("/sessions/two-factor/app?return_to=" + urllib.parse.quote(f.get("return_to", "/")))
        if u.path == "/sessions/two-factor":
            if f.get("app_otp") != CODE:
                return self._send(200, "<p>Two-factor authentication failed.</p>")
            w.signed_in = True
            return self._redirect(f.get("return_to", "/"))
        if u.path == "/sessions/sudo":
            if f.get("sudo_password") != GH_PASSWORD:
                return self._send(200, "<p>Incorrect password.</p>")
            w.sudo = True
            return self._redirect(f.get("return_to", "/"))
        if u.path == "/settings/apps/new":
            w.manifest = json.loads(f["manifest"])
            w.manifest["state"] = urllib.parse.parse_qs(u.query)["state"][0]
            if self._need_session():
                return
            return self._redirect("/settings/apps/new/confirm")
        if self._need_session():
            return
        if u.path == "/settings/apps/new/create":
            m = w.manifest
            return self._redirect(f"{m['redirect_url']}?code=c-{m['role']}&state={m['state']}")
        m = re.fullmatch(r"/apps/([a-z0-9-]+)/installations", u.path)
        if m:
            role = m.group(1).split("-")[1]
            if f.get("install_target") == "selected" and f.get("repository") == REPO:
                w.apps[role]["state"] = "ready"
            else:
                w.apps[role]["state"] = "refused_all_repos"
            return self._redirect("/settings/installations/1")
        m = re.fullmatch(r"/settings/apps/([a-z0-9-]+)/delete", u.path)
        if m:
            role = m.group(1).split("-")[1]
            if f.get("verify") == w.apps[role]["name"]:
                w.deleted.append(m.group(1))
                return self._redirect("/settings/apps")
            return self._send(200, "<p>The name does not match.</p>")
        return self._send(404, "<h1>404</h1>")


def serve(handler_cls, world: World, tls: Path | None = None):
    cls = type(handler_cls.__name__, (handler_cls,), {"world": world})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", _port()), cls)
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(tls / "cert.pem", tls / "key.pem")
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def cert(d: Path) -> Path:
    """A self-signed certificate for github.com: the browser is told to take it (the tests only)."""
    d.mkdir()
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=github.com",
                    "-keyout", str(d / "key.pem"), "-out", str(d / "cert.pem")], check=True, capture_output=True, timeout=60)
    return d


@pytest.fixture
def stand(tmp_path):
    """A throwaway gateway's kirocrew that mints the link, the stand's secret files, a `2fa` stub."""
    world = World()
    gws, ghs = serve(GatewayHandler, world), serve(GithubHandler, world, cert(tmp_path / "tls"))
    port = gws.server_address[1]
    world.gateway, world.github = f"http://127.0.0.1:{port}", f"https://127.0.0.1:{ghs.server_address[1]}"
    root = tmp_path / "e2e-1"
    bin_ = root / "home" / ".local" / "bin"
    bin_.mkdir(parents=True)
    kc = bin_ / "kirocrew"
    kc.write_text(f'#!/bin/sh\n[ "$1 $2 $3" = "token --port {port}" ] || exit 3\n'
                  f'[ "$HOME" = "{root}/home" ] || exit 4\n'
                  f'echo "Open http://127.0.0.1:{port}/?token={DASH_TOKEN}"\n')
    kc.chmod(0o755)
    st = tmp_path / "stand"
    host = st / "gitlab.example"
    host.mkdir(parents=True)
    st.chmod(0o700)
    host.chmod(0o700)
    (host / "secrets.yaml").write_text(f'operator: "{OPERATOR}"\n')
    (host / "secrets.yaml").chmod(0o600)
    (st / "github.yaml").write_text(f"login: {GH_LOGIN}\npassword: '{GH_PASSWORD}'\ntoken: \"{GH_TOKEN}\"\n")
    (st / "github.yaml").chmod(0o600)
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "2fa").write_text(f'#!/bin/sh\n[ "$1" = github ] && echo {CODE}\n')
    (tools / "2fa").chmod(0o755)
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    env = {**os.environ, "STAND": str(host), "TRIAL_STAND": str(st), "TRIAL_2FA": str(tools / "2fa"),
           "TRIAL_BROWSER_GITHUB_URL": world.github, "TRIAL_WAIT_SECS": "60"}
    env.pop("TRIAL_RUN", None)
    yield {"world": world, "root": root, "port": port, "run": run, "env": env, "tmp": tmp_path}
    gws.shutdown()
    ghs.shutdown()


def tb(s, *args, gateway=True, env=None):
    where = ["--root", str(s["root"]), "--port", str(s["port"])] if gateway else []
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(s["run"]), *where, *args],
                       capture_output=True, text=True, timeout=240, env={**s["env"], **(env or {})})
    out = s["run"] / "outputs"
    out.mkdir(exist_ok=True)
    (out / f"{len(list(out.iterdir())):02d}.txt").write_text(r.stdout + r.stderr)
    return r


def no_leak(s):
    """leakscan.py over all the commands printed, the browser's storage and the page texts."""
    also = s["tmp"] / "also"
    also.mkdir(exist_ok=True)
    for name, v in (("gh-password", GH_PASSWORD), ("gh-token", GH_TOKEN), ("dashboard-token", DASH_TOKEN)):
        (also / name).write_text(v)
    pats = [r"glpat-", r"ghp_", r"token=[A-Za-z0-9]"]
    r = subprocess.run([sys.executable, str(LEAKSCAN), str(Path(s["env"]["STAND"]) / "secrets.yaml"),
                        *[x for f in sorted(also.iterdir()) for x in ("--also", str(f))],
                        *[x for p in pats for x in ("--pattern", p)], "--", str(s["run"])],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout
    assert "for 4 secret value(s)" in r.stdout


# ---------------------------------------------------------------- without a browser

def test_usage_without_a_command_or_a_gateway(tmp_path):
    def run(*a):
        return subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True, timeout=30,
                              env={k: v for k, v in os.environ.items() if k != "TRIAL_RUN"})
    assert run().returncode == 2
    assert "no run folder" in run("read").stderr
    assert "needs the gateway" in run("--run", str(tmp_path), "read").stderr
    assert "--root needs --port" in run("--run", str(tmp_path), "--root", str(tmp_path), "read").stderr
    assert "needs --repo" in run("--run", str(tmp_path), "--root", str(tmp_path), "--port", "1", "gl-accounts").stderr
    assert "no command 'pay'" in run("--run", str(tmp_path), "--root", str(tmp_path), "--port", "1", "pay").stderr


def test_shot_takes_only_an_address_on_this_machine(tmp_path):
    """Operation 1 (it#c3): `shot` needs no gateway and refuses, before any browser starts, every
    address but http on 127.0.0.1 or localhost with a port."""
    env = {k: v for k, v in os.environ.items() if k != "TRIAL_RUN"}
    for url in ("https://127.0.0.1:5600/", "http://example.org:80/", "http://127.0.0.1/", "http://u:p@127.0.0.1:5600/",
                "http://127.0.0.1.example.org:5600/", "file:///etc/passwd"):
        r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "shot", url], capture_output=True,
                           text=True, timeout=30, env=env)
        assert r.returncode == 1 and "shot takes http://127.0.0.1:<port>/<path> only" in r.stderr, url
    assert not (tmp_path / "browser").exists()
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "shot"], capture_output=True, text=True,
                       timeout=30, env=env)
    assert r.returncode == 2 and "shot takes 1 argument" in r.stderr


@needs_browser
def test_shot_saves_the_screenshot_of_the_application_in_a_fresh_context(tmp_path):
    """The person's storage holds a dashboard session cookie for 127.0.0.1 (another port):
    the application never receives it, and a request it makes off its own origin is aborted."""
    import http.server
    import threading
    seen = {"app": [], "other": []}

    def handler(name, page):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                seen[name].append(self.headers.get("Cookie"))
                b = page.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *_):
                pass
        return H

    other = http.server.HTTPServer(("127.0.0.1", 0), handler("other", "x"))
    app = http.server.HTTPServer(("127.0.0.1", 0), handler(
        "app", f'<html><body><h1>hello</h1><img src="http://127.0.0.1:{other.server_port}/pixel"></body></html>'))
    for s in (other, app):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    (tmp_path / "browser").mkdir(mode=0o700)
    (tmp_path / "browser" / "state.json").write_text(json.dumps({"origins": [], "cookies": [
        {"name": "kirocrew_session", "value": "person-session-0123", "domain": "127.0.0.1", "path": "/",
         "expires": -1, "httpOnly": True, "secure": False, "sameSite": "Lax"}]}))
    try:
        r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "shot",
                            f"http://127.0.0.1:{app.server_port}/"], capture_output=True, text=True, timeout=120)
    finally:
        app.shutdown()
        other.shutdown()
    assert r.returncode == 0, r.stderr
    png = Path(r.stdout.strip())
    assert png.parent == tmp_path / "pages" and png.suffix == ".png" and png.stat().st_size > 0
    assert "hello" in png.with_suffix(".txt").read_text()
    assert seen["app"] and all(c is None for c in seen["app"]), seen
    assert seen["other"] == []
    # The person's storage is the one it was.
    assert "person-session-0123" in (tmp_path / "browser" / "state.json").read_text()


def test_a_loose_secret_file_is_refused(tmp_path):
    sys.path.insert(0, str(TRIAL))
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    d = tmp_path / "s"
    d.mkdir(mode=0o700)
    f = d / "github.yaml"
    f.write_text("token: abc\n")
    f.chmod(0o644)
    with pytest.raises(tbm.Fail, match="readable by others"):
        tbm.yaml_value(f, "token")
    f.chmod(0o600)
    assert tbm.yaml_value(f, "token") == "abc"
    f.write_text("token: abc # a note\npassword: 'pw #1 x' # its note\nlogin: \"a#b\"\n")
    assert [tbm.yaml_value(f, k) for k in ("token", "password", "login")] == ["abc", "pw #1 x", "a#b"]
    with pytest.raises(tbm.Fail, match="no key named"):
        tbm.secret("seed-owner")
    assert tbm.redact("http://h/?token=abc&x=1#state=s") == "http://h/?token=<x>&x=1#state=<x>"
    assert tbm.origin("https://github.com/login?x=1") == tbm.origin("https://GitHub.com:443/") == "https://github.com"
    for other in ("https://github.com.example.org/login", "http://github.com/login", "https://gist.github.com/"):
        assert tbm.origin(other) != "https://github.com"
    assert tbm.origin("http://127.0.0.1:5520/x") != tbm.origin("http://localhost:5520/x")


def test_home_without_port_reads_the_factory_gateway_from_its_home(tmp_path):
    """--home: the port from the home's config.json, its core's kirocrew, the factory's own env."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    root = tmp_path / "e2e-1"
    home, user = root / "factory", root / "home"
    home.mkdir(parents=True)
    user.mkdir()
    (home / "config.json").write_text('{"dashboard": {"url": "http://127.0.0.1:5491"}}')
    core = Path(f"{home}-core") / "bin"
    core.mkdir(parents=True)
    (core / "kirocrew").write_text('#!/bin/sh\necho "$1 $2 $3|$HOME|$KIROCREW_HOME|$KIROCREW_PORT|$KIROCREW_VENV" >&2\n'
                                   'echo "Open http://127.0.0.1:5491/?token=t0123456789abcdef"\n')
    (core / "kirocrew").chmod(0o755)
    gw = tbm.Gateway(home=str(home))
    assert gw.port == 5491 and gw.base == "http://127.0.0.1:5491"
    assert gw.kirocrew == core / "kirocrew"
    assert (gw.env["HOME"], gw.env["KIROCREW_HOME"], gw.env["KIROCREW_VENV"]) == (str(user), str(home), f"{home}-core")
    assert gw.env["PATH"].startswith(f"{home}-core/bin:")
    assert gw.link() == "http://127.0.0.1:5491/?token=t0123456789abcdef"
    (home / "config.json").write_text("{}")
    with pytest.raises(tbm.Fail, match="names its port"):
        tbm.Gateway(home=str(home))
    # #276 item 3: no port in config.json: the one install.sh factory wrote for this home.
    reg = user / ".issue-radar-ee" / "factories"
    reg.parent.mkdir()
    reg.write_text(f"{root}/other 5492\n{home} 5493\n")
    gw = tbm.Gateway(home=str(home))
    assert gw.port == 5493 and gw.env["KIROCREW_PORT"] == "5493"


# ---------------------------------------------------------------- with the browser

@needs_browser
def test_say_then_read_prints_the_answer(stand):
    r = tb(stand, "say", "answer with the single word pong")
    assert r.returncode == 0, r.stderr
    r = tb(stand, "read")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "pong"
    assert stand["world"].chats == ["/chat/new-session?sid=chat-1"] * 2  # read went back to the same chat
    st = stand["run"] / "browser" / "state.json"
    assert oct(st.stat().st_mode & 0o777) == "0o600"
    assert sorted(p.suffix for p in (stand["run"] / "pages").iterdir()) == [".png", ".png", ".txt", ".txt"]
    no_leak(stand)


@needs_browser
def test_say_finds_a_long_answer_that_pushes_older_messages_out_of_the_page(stand):
    """#464: the trial's `say` waited out its limit (27 minutes) after the Triage plan, which the
    agent had answered in 28 s. It took a new answer to mean more assistant messages in the page
    than before, and the chat keeps only a window of messages: after a long answer the page held
    no more of them. The answer is now the last assistant message, changed since before the say."""
    stand["env"]["TRIAL_WAIT_SECS"] = "25"
    for _ in range(2):  # the same answer twice: a new message with the old text is an answer too
        r = tb(stand, "say", "answer with the single word pong")
        assert r.returncode == 0 and "answered (4 characters)" in r.stdout, r.stderr
    r = tb(stand, "say", "long plan please")
    assert r.returncode == 0, r.stderr
    assert "answered (" in r.stdout and "no finished answer" not in r.stderr
    said = [json.loads(x)["text"] for x in (stand["run"] / "answered.jsonl").read_text().splitlines()]
    assert said[:2] == ["pong", "pong"] and said[2].startswith("Plan: apply this line") and len(said) == 3


@needs_browser
def test_read_and_the_saved_page_keep_the_text_of_a_code_block(stand):
    """#303 item 5: `read` and the saved page texts printed the word "code" for every code block of
    an answer, so the commands an agent gave could not be read."""
    assert tb(stand, "say", "code please").returncode == 0
    r = tb(stand, "read")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "```\nbash install.sh check\necho done\n```" in out, out
    assert "Run this:" in out and "Then tell me." in out
    page = sorted((stand["run"] / "pages").glob("*-read.txt"))[-1].read_text()
    assert "bash install.sh check" in page and "echo done" in page


@needs_browser
def test_press_until_idle_presses_every_card_of_a_turn_in_one_browser(stand):
    """#303 item 6: `press "Allow once"` started one browser per card; `--until-idle` keeps one
    browser for the turn and presses each card as it comes, until the turn is over."""
    s, w = stand, stand["world"]
    assert tb(s, "say", "three cards please").returncode == 0
    r = tb(s, "press", "--until-idle", "Allow once")
    assert r.returncode == 0, r.stderr
    assert w.pressed == ["Allow once 1", "Allow once 2", "Allow once 3"], w.pressed
    assert "the turn is over: pressed Allow once 3 time(s)" in r.stdout
    assert "--until-idle is for press" in tb(s, "press", "--until-idle", "x", "--page", "/").stderr


@needs_browser
def test_open_next_and_type_key_fill_a_field_of_the_page(stand):
    s = stand
    assert "no address" in tb(s, "open-next").stderr
    (s["run"] / "opened").write_text(f"http://127.0.0.1:{s['port']}/fixture/key\n")
    r = tb(s, "open-next")
    assert r.returncode == 0, r.stderr
    r = tb(s, "type-key", "Your GitLab token", "--secret", "operator", "--submit", "Save")
    assert r.returncode == 0, r.stderr
    assert s["world"].typed == [OPERATOR]
    assert OPERATOR not in r.stdout + r.stderr
    assert "no address" in tb(s, "open-next").stderr
    no_leak(s)


@needs_browser
def test_gl_accounts_presses_create_and_waits_for_every_role(stand):
    r = tb(stand, "gl-accounts", "--repo", "grp/calc")
    assert r.returncode == 0, r.stderr
    assert stand["world"].created
    assert r.stdout.split() == ["automation:", "done", "merger:", "done", "triager:", "done"]
    no_leak(stand)


@needs_browser
@pytest.mark.parametrize("repo", ["ee-trial/trial-1", "ee-trial/other"])
def test_use_factory_reads_the_plan_and_changes_it(stand, repo):
    """Opened at the preview's address the page reads the plan by itself; otherwise the button does."""
    r = tb(stand, "use-factory", "--repo", repo, "--host", "stand.example")
    assert r.returncode == 0, r.stderr
    assert stand["world"].merger_applied == ["d1"]
    assert stand["world"].merger_plans == 1          # read once: the disabled "Reading…" is never pressed
    assert "run: .kcfactory/factory-merger.py" in r.stdout and r.stdout.strip().endswith("changed")
    assert (stand["run"] / "pages").is_dir()
    no_leak(stand)


@needs_browser
def test_use_factory_that_did_not_change_everything_fails(stand):
    stand["world"].merger_fails = True
    r = tb(stand, "use-factory", "--repo", "ee-trial/trial-1", "--host", "stand.example")
    assert r.returncode == 1 and "did not happen in full" in r.stderr


@needs_browser
def test_design_opens_the_design_chat_and_say_and_read_work_in_it(stand):
    """#457: "Design in chat" on the issue's page; the chat it opens becomes this gateway's."""
    s = stand
    r = tb(s, "design", "--repo", "ee-trial/trial-1", "--issue", "7", "--host", "stand.example")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "opened the design chat of #7"
    assert s["world"].pressed == ["design-chat"]
    assert (s["run"] / "browser" / f"chat-{s['port']}").read_text() == "/chat/design-7?sid=design"
    assert tb(s, "say", "a one-page app").returncode == 0
    r = tb(s, "read")
    assert r.returncode == 0 and r.stdout.strip() == "pong", r.stderr
    assert s["world"].chats == ["/chat/design-7?sid=design"] * 3
    no_leak(s)


@needs_browser
def test_hand_over_presses_the_button_and_waits_for_the_filed_steps(stand):
    """After it, say and read are in the start's chat again, where the agent waits for the person."""
    s = stand
    kept = s["run"] / "browser" / f"chat-{s['port']}"
    assert tb(s, "press", "New product on the factory", "--page", "/").returncode == 0
    assert kept.read_text() == "/chat/new-session?sid=product"
    assert tb(s, "design", "--repo", "ee-trial/trial-1", "--issue", "7", "--host", "stand.example").returncode == 0
    assert kept.read_text() == "/chat/design-7?sid=design"
    s["world"].design = "proposed"
    r = tb(s, "hand-over", "--repo", "ee-trial/trial-1", "--issue", "7", "--host", "stand.example")
    assert r.returncode == 0, r.stderr
    assert r.stdout.splitlines() == ["1 The page #8", "2 The greeting #9", "filed: 2 step(s)",
                                     "say and read are in the chat before the design again"]
    assert s["world"].pressed == ["design-chat", "hand-over"]
    assert kept.read_text() == "/chat/new-session?sid=product"
    assert oct(kept.stat().st_mode & 0o777) == "0o600"
    assert not (s["run"] / "browser" / f"chat-{s['port']}-before-design").exists()
    no_leak(s)


@needs_browser
@pytest.mark.parametrize("state,said", [
    ("blocked", "cannot be pressed now: The design changed since it was proposed."),
    ("refused", "the hand-over was refused: The design on its branch changed."),
    ("cut", "the hand-over stopped part of the way: Some steps are not issues yet."),
])
def test_a_hand_over_the_page_does_not_take_fails_with_its_reason(stand, state, said):
    s = stand
    s["world"].design = state
    r = tb(s, "hand-over", "--repo", "ee-trial/trial-1", "--issue", "7", "--host", "stand.example")
    assert r.returncode == 1 and said in r.stderr, r.stderr
    assert s["world"].pressed == ([] if state == "blocked" else ["hand-over"])


def test_design_and_hand_over_need_the_repository_and_the_issue(stand):
    for cmd in ("design", "hand-over"):
        assert "needs --repo" in tb(stand, cmd, "--issue", "7").stderr
        assert "needs --issue" in tb(stand, cmd, "--repo", "ee-trial/trial-1").stderr
        assert "needs --issue" in tb(stand, cmd, "--repo", "ee-trial/trial-1", "--issue", "x").stderr


def test_use_factory_needs_the_repository_and_its_host(stand):
    assert "needs --repo" in tb(stand, "use-factory").stderr
    assert "needs --host" in tb(stand, "use-factory", "--repo", "ee-trial/trial-1").stderr


@needs_browser
def test_gh_app_creates_and_installs_each_app_then_gh_app_delete_removes_one(stand):
    s, w = stand, stand["world"]
    r = tb(s, "gh-app", "--repo", f"{OWNER}/{REPO}")
    assert r.returncode == 0, r.stderr
    assert {a["state"] for a in w.apps.values()} == {"ready"}
    ids = [x["id"] for x in made.read(s["run"]) if x["kind"] == "app"]
    assert ids == [w.slug(r) for r in ROLES]
    assert all(x["forge"] == "github" for x in made.read(s["run"]))
    slug = w.slug("merger")
    r = tb(s, "gh-app-delete", slug, gateway=False)
    assert r.returncode == 0, r.stderr
    assert w.deleted == [slug] and w.sudo
    r = tb(s, "gh-app-delete", slug, gateway=False)
    assert r.returncode == 0 and f"{slug}: gone" in r.stdout
    no_leak(s)


@needs_browser
def test_type_key_types_only_on_the_gateways_own_origin(stand):
    """The agent under test picks the address: a key never goes to a page or a form elsewhere."""
    s = stand
    other = f"http://localhost:{s['port']}"
    gw = f"http://127.0.0.1:{s['port']}"
    (s["run"] / "opened").write_text(f"{other}/fixture/key\n{gw}/fixture/away\n{gw}/fixture/elsewhere\n")
    for _ in range(3):
        assert tb(s, "open-next").returncode == 0
        r = tb(s, "type-key", "Your GitLab token", "--secret", "operator", "--submit", "Save")
        assert r.returncode == 1, r.stdout
        assert "only on" in r.stderr or "not to the gateway" in r.stderr, r.stderr
    assert s["world"].typed == []
    no_leak(s)


@needs_browser
def test_gh_app_delete_of_an_app_already_gone_when_signed_out_says_gone(stand):
    """trial-clean.sh runs it again after the storage is deleted: sign-in first, then the 404."""
    s, w = stand, stand["world"]
    slug = w.slug("triager")
    w.deleted.append(slug)
    assert not w.signed_in
    r = tb(s, "gh-app-delete", slug, gateway=False)
    assert r.returncode == 0, r.stderr
    assert f"{slug}: gone" in r.stdout and w.signed_in
    no_leak(s)


@needs_browser
def test_a_key_command_that_stops_takes_no_screenshot(stand):
    """A plain-text field holds the key when the command stops: the page is saved as text only."""
    s = stand
    (s["run"] / "opened").write_text(f"http://127.0.0.1:{s['port']}/fixture/plain\n")
    assert tb(s, "open-next").returncode == 0
    before = {p.name for p in (s["run"] / "pages").iterdir()}
    r = tb(s, "type-key", "Your GitLab token", "--secret", "operator", "--submit", "No such button")
    assert r.returncode == 1
    new = {p.name for p in (s["run"] / "pages").iterdir()} - before
    assert new and all(n.endswith(".txt") for n in new), new
    assert s["world"].typed == []
    no_leak(s)


# ---------------------------------------------------------------- the run's pictures (#256)

def test_a_named_shot_is_refused_before_a_browser_starts(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("TRIAL_RUN", "GITLAB_URL")}

    def run(*a):
        return subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), *a], capture_output=True,
                              text=True, timeout=30, env=env)

    gw = ["--root", str(tmp_path), "--port", "5999"]
    cases = [
        ([*gw, "shot", "http://127.0.0.1:5999/", "setup-green"], "needs --forge gitlab|github"),
        ([*gw, "--forge", "gitlab", "shot", "http://127.0.0.1:5999/", "Setup Green"], "is no picture name"),
        ([*gw, "--forge", "gitlab", "shot", "http://127.0.0.1:5999/?token=abc0123456789", "x"], "one-time link"),
        ([*gw, "--forge", "github", "shot", "https://example.org/acct/repo/pull/4", "mr-reviews"],
         "neither the gateway's page"),
        (["--forge", "gitlab", "shot", "http://127.0.0.1:5999/", "setup-green"], "neither the gateway's page"),
    ]
    for args, says in cases:
        r = run(*args)
        assert r.returncode == 1 and says in r.stderr, (args, r.stderr)
    assert not (tmp_path / "browser").exists() and not list(tmp_path.glob("shots-*"))


@needs_browser
def test_a_named_shot_of_the_gateway_is_its_page_signed_in_at_1440x900(stand):
    import struct
    base = f"http://127.0.0.1:{stand['port']}"
    r = tb(stand, "--forge", "gitlab", "shot", f"{base}/", "setup-green")
    assert r.returncode == 0, r.stderr
    png = Path(r.stdout.strip())
    assert png == stand["run"] / "shots-gitlab" / "01-setup-green.png"
    head = png.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", head[16:24]) == (1440, 900)
    assert oct(png.stat().st_mode & 0o777) == "0o600"
    # The second picture is numbered after the first, its twin on GitHub would sit in shots-github.
    r = tb(stand, "--forge", "gitlab", "shot", f"{base}/apps/issue-radar-ee", "radar-in-work")
    assert r.returncode == 0 and r.stdout.strip().endswith("02-radar-in-work.png"), r.stderr
    # A page that shows a key is never saved.
    r = tb(stand, "--forge", "gitlab", "shot", f"{base}/fixture/shows-a-key", "leak")
    assert r.returncode == 1 and "shows a one-time link or a key" in r.stderr
    assert sorted(p.name for p in (stand["run"] / "shots-gitlab").iterdir()) == ["01-setup-green.png", "02-radar-in-work.png"]
    no_leak(stand)


# ---------------------------------------------------------------- the run's video (#443)

def _module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    return tbm


def _el(eid: int, payload: bytes) -> bytes:
    """A Matroska element with a one-byte size where it fits, as ffmpeg writes small ones."""
    size = bytes([0x80 | len(payload)]) if len(payload) < 127 else b"\x01" + len(payload).to_bytes(7, "big")
    return eid.to_bytes((eid.bit_length() + 7) // 8, "big") + size + payload


def _webm(clusters: list[tuple[int, list[tuple[int, bytes]]]], width: int = 1440) -> bytes:
    """A small WebM file: one VP9 track of 40 ms frames; each cluster (time, [(relative time, frame)])."""
    import struct
    head = _el(0x1A45DFA3, _el(0x4282, b"webm") + _el(0x4287, b"\x04"))
    info = _el(0x1549A966, _el(0x2AD7B1, (1_000_000).to_bytes(3, "big")) + _el(0x4489, struct.pack(">d", 1.0)))
    video = _el(0xE0, _el(0xB0, width.to_bytes(2, "big")) + _el(0xBA, (900).to_bytes(2, "big")))
    tracks = _el(0x1654AE6B, _el(0xAE, _el(0xD7, b"\x01") + _el(0x86, b"V_VP9") + _el(0x83, b"\x01")
                                  + _el(0x23E383, (40_000_000).to_bytes(4, "big")) + video))
    body = b""
    for time, blocks in clusters:
        body += _el(0x1F43B675, _el(0xE7, time.to_bytes(4, "big")) + _el(0xA7, b"\x00") + b"".join(
            _el(0xA3, b"\x81" + rel.to_bytes(2, "big") + b"\x80" + frame) for rel, frame in blocks))
    seg = info + tracks + body
    return head + b"\x18\x53\x80\x67" + b"\x01" + len(seg).to_bytes(7, "big") + seg


def _frames(tbm, data: bytes) -> list[tuple[int, bytes]]:
    """(absolute time, frame) of every block of a WebM file, read with the script's own reader."""
    out = []
    seg = next((d, e) for eid, _, d, e in tbm._elements(data, 0, len(data)) if eid == tbm.SEGMENT)
    for eid, _, d, e in tbm._elements(data, *seg):
        if eid != tbm.CLUSTER:
            continue
        time = 0
        for cid, _, cd, ce in tbm._elements(data, d, e):
            assert cid not in tbm.CLUSTER_PLACE, "a moved cluster keeps no position"
            if cid == tbm.CLUSTER_TIME:
                time = int.from_bytes(data[cd:ce], "big")
            elif cid == tbm.SIMPLE_BLOCK:
                out.append((time + int.from_bytes(data[cd + 1:cd + 3], "big", signed=True), data[cd + 4:ce]))
    return out


def test_film_joins_the_videos_in_step_order_and_moves_each_ones_time_on(tmp_path):
    """#443: Playwright's own ffmpeg cannot join (no concat demuxer, no concat filter, no image
    decoder), so `film` puts the files' clusters one after the other, each file's times moved on
    by the length of the ones before it. No browser and no ffmpeg needed."""
    tbm = _module()
    d = tmp_path / "video-gitlab"
    d.mkdir(parents=True)
    # Step 1: two clusters, its last frame at 1040 ms; it is 1080 ms long. Step 2 opened two pages.
    (d / "01-say-opening.webm").write_bytes(_webm([(0, [(0, b"A0"), (40, b"A1")]), (1000, [(0, b"A2"), (40, b"A3")])]))
    (d / "02-press-approve.webm").write_bytes(_webm([(0, [(0, b"B0"), (40, b"B1")])]))
    (d / "02-press-approve-p2.webm").write_bytes(_webm([(0, [(0, b"C0")])]))
    (d / "10-read.webm").write_bytes(_webm([(0, [(0, b"D0")])]))
    (d / "skipped.txt").write_text("03-type-key: no video, type-key types a key\n")
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "film"], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 0, r.stderr
    film = d / "trial.webm"
    assert r.stdout.startswith(f"{film} ") and "4 part(s)" in r.stdout and "at 1x speed" in r.stdout, r.stdout
    assert oct(film.stat().st_mode & 0o777) == "0o600"
    data = film.read_bytes()
    assert _frames(tbm, data) == [(0, b"A0"), (40, b"A1"), (1000, b"A2"), (1040, b"A3"),
                                  (1080, b"B0"), (1120, b"B1"), (1160, b"C0"), (1200, b"D0")]
    f = tbm._webm(film)
    assert f["duration"] == 1240.0 and f["sig"] == tbm._webm(d / "10-read.webm")["sig"]
    # Run again: the joined file is not a part of itself.
    assert subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "film"], capture_output=True,
                          text=True, timeout=60).returncode == 0
    assert film.read_bytes() == data
    # A file of another size is not joined; a run with no video says how to record one.
    (d / "11-read.webm").write_bytes(_webm([(0, [(0, b"E0")])], width=720))
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "film"], capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 1 and "11-read.webm is not of the same codec, size or time scale" in r.stderr
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path / "none"), "film"], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 1 and "TRIAL_VIDEO=1 and --forge or TRIAL_FORGE" in r.stderr


def _ten_minutes(frames: str) -> bytes:
    """A stub recording of ten minutes of declared length: a frame every 40 ms for its first
    second, then one cluster a minute, and the file's own duration of 600 000 ms."""
    import struct
    data = _webm([(0, [(k * 40, f"{frames}{k}".encode()) for k in range(25)])]
                 + [(m * 60_000, [(0, f"{frames}m{m}".encode())]) for m in range(1, 10)])
    return data.replace(_el(0x4489, struct.pack(">d", 1.0)), _el(0x4489, struct.pack(">d", 600_000.0)))


def test_film_of_twenty_minutes_is_five_minutes_and_no_larger_than_its_parts(tmp_path):
    """#454: two stub recordings of ten minutes each are joined into a film of at most five
    minutes, no larger than the two files; with no Playwright ffmpeg every frame is kept, sped up."""
    tbm = _module()
    d = tmp_path / "video-gitlab"
    d.mkdir(parents=True)
    (d / "01-say-opening.webm").write_bytes(_ten_minutes("A"))
    (d / "02-read-answer.webm").write_bytes(_ten_minutes("B"))
    parts = sum(f.stat().st_size for f in d.iterdir())
    env = {**os.environ, "HOME": str(tmp_path), "PLAYWRIGHT_BROWSERS_PATH": str(tmp_path / "no-browsers")}
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "film"], capture_output=True, text=True,
                       timeout=60, env=env)
    assert r.returncode == 0, r.stderr
    film = d / "trial.webm"
    f = tbm._webm(film)
    assert f["length"] * f["scale"] / 1e9 <= 300, f
    assert film.stat().st_size <= parts, (film.stat().st_size, parts)
    assert "20.0 min at 4x speed: 5.0 min" in r.stdout and "every frame is kept" in r.stdout, r.stdout
    assert [fr for _, fr in _frames(tbm, film.read_bytes())][:2] == [b"A0", b"A1"]   # no frame is touched
    assert not (d / ".trial.webm.part").exists() and "half" not in r.stdout


def test_a_film_over_twenty_megabytes_is_refused_without_ffmpeg(tmp_path, monkeypatch):
    """#458: run 4's film of 4 min 45 s at full speed was 56 MB. A film is made again when it is
    over FILM_MAX_BYTES, at a bit rate that fits; with no Playwright ffmpeg to do it, film fails."""
    tbm = _module()
    d = tmp_path / "video-gitlab"
    d.mkdir(parents=True)
    (d / "01-say-opening.webm").write_bytes(_ten_minutes("A"))
    monkeypatch.setattr(tbm, "FILM_MAX_SECS", 3600)            # no speed-up: the full-speed case
    monkeypatch.setattr(tbm, "FILM_MAX_BYTES", 16)
    monkeypatch.setattr(tbm, "playwright_ffmpeg", lambda: None)
    with pytest.raises(tbm.Fail) as e:
        tbm.film(tmp_path, "gitlab")
    assert "more than 0 MB" in str(e.value) and "ffmpeg" in str(e.value)
    # The bit rate keeps the film under 20 MB: run 4's 285 s fit, and a five-minute film too.
    fresh = _module()
    assert fresh.FILM_MAX_BYTES == 20 * 1024 * 1024
    assert fresh.film_bitrate(285) * 285 / 8 <= fresh.FILM_MAX_BYTES * 0.9
    assert fresh.film_bitrate(300) * 300 / 8 <= fresh.FILM_MAX_BYTES and fresh.film_bitrate(1) == fresh.FILM_MAX_BITRATE


def test_what_say_records_is_what_it_b3_reads(tmp_path):
    """#458, review of !485: `note_said` (called by `say`) writes the record that op2's
    `said_lines` reads the person's acceptance from, line by line, in order."""
    tbm = _module()
    sys.path[:0] = [str(SCRIPT.parent / "checks"), str(SCRIPT.parent.parent / "e2e")]
    import op2
    run = tmp_path / "run"
    assert op2.said_lines(run) is None
    tbm.note_said(run, "yes")
    tbm.note_said(run, "I accept the risk, in writing; use the stand's key — the CI-only one")
    assert op2.said_lines(run) == ["yes", "I accept the risk, in writing; use the stand's key — the CI-only one"]
    assert any(op2.quotes(t, op2.ACCEPT_CI_RISK) for t in op2.said_lines(run))
    assert (run / op2.SAID).name == "said.jsonl"


def test_what_say_records_of_the_agent_is_what_it_b7_reads_without_a_key(tmp_path):
    """#462: `note_answer` (called by `say` for each new answer) writes the record op2's
    `answered_lines` reads, in order, with a one-time link's value and a key's shape taken out."""
    tbm = _module()
    sys.path[:0] = [str(SCRIPT.parent / "checks"), str(SCRIPT.parent.parent / "e2e")]
    import op2
    run = tmp_path / "run"
    assert op2.answered_lines(run) is None
    tbm.note_answer(run, "The door answered not_a_chat.\ncarrier config ~/.kirocrew-factory export")
    tbm.note_answer(run, "Open http://127.0.0.1:5480/?token=abcdef0123456789 with glpat-" + "x" * 20)
    got = op2.answered_lines(run)
    assert got[0] == "The door answered not_a_chat.\ncarrier config ~/.kirocrew-factory export"
    assert "abcdef0123456789" not in got[1] and "glpat-" + "x" * 20 not in got[1] and "?token=<x>" in got[1]
    assert (run / op2.ANSWERED).name == "answered.jsonl"


def test_the_apps_first_page_is_the_same_place_with_or_without_its_hash():
    """#458: `press --page "/apps/issue-radar-ee#/"` landed on `/apps/issue-radar-ee` and pressed nothing."""
    tbm = _module()
    assert tbm.same_place("http://h/apps/issue-radar-ee", "http://h/apps/issue-radar-ee#/")
    assert tbm.same_place("http://h/apps/issue-radar-ee#/", "http://h/apps/issue-radar-ee")
    assert not tbm.same_place("http://h/apps/issue-radar-ee#/setup", "http://h/apps/issue-radar-ee#/")
    assert not tbm.same_place("http://h/apps/issue-radar-ee", "http://h/apps/issue-radar-ee#/setup")


@pytest.mark.parametrize("url, yes", [
    ("https://gitlab.stand.invalid/users/sign_in", True), ("https://github.com/login", True),
    ("https://github.com/session", True), ("https://gitlab.stand.invalid/ee-trial/trial-1/-/issues/1", False),
    ("https://github.com/acct/trial-1/pull/4", False)])
def test_a_code_hosts_sign_in_page_is_told_from_its_page(url, yes):
    assert _module().is_sign_in(url) is yes


def test_a_step_name_is_checked_before_a_browser_starts(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(tmp_path), "--root", str(tmp_path), "--port", "5999",
                        "--forge", "gitlab", "--step", "Say It", "read"], capture_output=True, text=True, timeout=30,
                       env={k: v for k, v in os.environ.items() if k != "TRIAL_RUN"})
    assert r.returncode == 2 and "'Say It' is no step name" in r.stderr
    assert not (tmp_path / "browser").exists() and not list(tmp_path.glob("video-*"))


def _ffmpeg():
    try:
        return _module().playwright_ffmpeg()
    except Exception:  # noqa: BLE001
        return None


@needs_browser
@pytest.mark.skipif(not _ffmpeg(), reason="Playwright's ffmpeg is not installed")
def test_each_command_leaves_its_video_and_film_joins_them(stand):
    """#443, done when: two commands against the gateway stub leave two .webm files named by
    their steps; a page `shot` refuses leaves none, only its line in skipped.txt; `film` joins
    them into trial.webm, which Playwright's ffmpeg can read."""
    s = stand
    s["env"].update({"TRIAL_VIDEO": "1", "TRIAL_FORGE": "gitlab"})
    assert tb(s, "--step", "opening", "say", "answer with the single word pong").returncode == 0
    assert tb(s, "--step", "answer", "read").returncode == 0
    base = f"http://127.0.0.1:{s['port']}"
    r = tb(s, "--step", "leak", "--forge", "gitlab", "shot", f"{base}/fixture/shows-a-key", "leak")
    assert r.returncode == 1 and "shows a one-time link or a key" in r.stderr
    d = s["run"] / "video-gitlab"
    assert sorted(p.name for p in d.iterdir()) == ["01-say-opening.webm", "02-read-answer.webm", "skipped.txt"]
    assert (d / "skipped.txt").read_text() == "03-shot-leak: no video, shot refused the page\n"
    for f in ("01-say-opening.webm", "02-read-answer.webm"):
        assert (d / f).read_bytes()[:4] == b"\x1a\x45\xdf\xa3" and oct((d / f).stat().st_mode & 0o777) == "0o600"
    # type-key never films: the step is numbered and noted, no file.
    (s["run"] / "opened").write_text(f"{base}/fixture/key\n")
    assert tb(s, "--step", "token-page", "open-next").returncode == 0
    assert tb(s, "--step", "token", "type-key", "Your GitLab token", "--secret", "operator", "--submit",
              "Save").returncode == 0
    lines = (d / "skipped.txt").read_text().splitlines()
    assert lines[-1] == "05-type-key-token: no video, type-key types a key"
    assert (d / "04-open-next-token-page.webm").is_file()
    r = tb(s, "film", gateway=False)
    assert r.returncode == 0, r.stderr
    film = d / "trial.webm"
    assert r.stdout.startswith(f"{film} ") and "3 part(s)" in r.stdout
    assert film.stat().st_size and film.read_bytes()[:4] == b"\x1a\x45\xdf\xa3"
    assert not (d / ".rec").exists()
    # #454: sped up past its longest length, Playwright's ffmpeg makes it again at 25 frames a
    # second; never larger than its parts, still a WebM file.
    import contextlib
    import io
    tbm = _module()
    tbm.FILM_MAX_SECS = 0.5
    parts = sum(p.stat().st_size for p in tbm.video_parts(d))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert tbm.film(s["run"], "gitlab") == 0
    assert "x speed" in out.getvalue() and "frames a second" in out.getvalue(), out.getvalue()
    assert film.read_bytes()[:4] == b"\x1a\x45\xdf\xa3" and film.stat().st_size <= parts
    no_leak(s)


# ---------------------------------------------------------------- #276: the kit's seven gaps

@needs_browser
def test_say_on_a_fresh_gateway_skips_the_first_run_tour_and_keeps_one_chat_per_gateway(stand):
    """Items 4 and 2: the tour would move the page to Schedule and the composer would never show."""
    s = stand
    r = tb(s, "say", "answer with the single word pong")
    assert r.returncode == 0, r.stderr
    # #458: what the person typed is in the run's record, for it#b3.
    assert [json.loads(x)["text"] for x in (s["run"] / "said.jsonl").read_text().splitlines()] == [
        "answer with the single word pong"]
    # #462: and what the agent answered, for it#b7.
    assert [json.loads(x)["text"] for x in (s["run"] / "answered.jsonl").read_text().splitlines()] == ["pong"]
    assert s["world"].schedule == 0
    assert (s["run"] / "browser" / f"chat-{s['port']}").read_text().startswith("/chat/new-session?sid=chat-1")
    assert not (s["run"] / "browser" / "chat").exists()
    no_leak(s)


@needs_browser
def test_press_presses_the_newest_card_in_the_chat_and_a_button_of_a_page(stand):
    """Item 2: an approval card in the agent's answer; "New product on the factory" opens a chat,
    which becomes the chat of this gateway."""
    s, w = stand, stand["world"]
    assert tb(s, "say", "card one").returncode == 0
    assert tb(s, "say", "card two").returncode == 0
    r = tb(s, "press", "Approve")
    assert r.returncode == 0 and r.stdout.strip() == "pressed Approve", r.stderr
    assert w.pressed == ["Approve"]
    assert "no button or link named 'Approve all'" in tb(s, "press", "Approve all").stderr
    r = tb(s, "press", "New product on the factory", "--page", "/")
    assert r.returncode == 0, r.stderr
    assert (s["run"] / "browser" / f"chat-{s['port']}").read_text() == "/chat/new-session?sid=product"
    assert "--page is a path on the gateway" in tb(s, "press", "x", "--page", "https://example.org/").stderr
    no_leak(s)


@needs_browser
def test_press_keeps_a_chat_that_opens_late_and_read_reads_it(stand):
    """#450 item 2: the press opens the chat after the page went quiet (the start's chat in !461);
    press keeps its address, and read reads the agent's answer there, not a new empty chat."""
    s = stand
    r = tb(s, "press", "Start later", "--page", "/")
    assert r.returncode == 0, r.stderr
    kept = (s["run"] / "browser" / f"chat-{s['port']}").read_text()
    assert kept == "/chat/new-product-on-the-factory?sid=start", kept
    r = tb(s, "read")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "Five questions first"
    no_leak(s)


@needs_browser
def test_fill_types_text_and_a_key_into_a_named_dialog(stand):
    """Item 2: "Connect a repository", the key from the stand's secret file, never printed."""
    s, w = stand, stand["world"]
    r = tb(s, "fill", "Connect a repository", "--page", "/apps/issue-radar-ee#/connect",
           "--set", "Repository address=https://gitlab.example/grp/new", "--key", "Your access token=operator",
           "--submit", "Connect")
    assert r.returncode == 0, r.stderr
    assert w.connected == [("https://gitlab.example/grp/new", OPERATOR)]
    assert OPERATOR not in r.stdout + r.stderr
    assert "Your access token (operator)" in r.stdout
    assert "no dialog 'Add a crew'" in tb(s, "fill", "Add a crew", "--set", "Name=x").stderr
    # --open: the dialog opened by its button first.
    r = tb(s, "fill", "Add a crew", "--page", "/", "--open", "Open the dialog", "--set", "Name=bode", "--submit", "Save")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-1] == "saved:bode" and "filled Name in Add a crew, pressed Save" in r.stdout
    # #303 item 4: the dialog is found by the heading it shows, too (the crew editor's name is
    # "Create a new Crew", its heading "New Crew").
    r = tb(s, "fill", "New Crew", "--page", "/", "--open", "Open the dialog", "--set", "Name=jrr", "--submit", "Save")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-1] == "saved:jrr"
    assert "--key takes <field>=<operator|github-token>" in tb(s, "fill", "D", "--key", "Token=seed").stderr
    assert "--set and --key are for fill" in tb(s, "say", "x", "--set", "a=b").stderr
    no_leak(s)


@needs_browser
def test_fill_opens_its_page_first_and_fills_there(stand):
    """#442 item 4: fill --page /settings/secrets opens Settings > Secrets before it fills, as
    press --page does, although the first visit moves on to the chat after the page went quiet."""
    s, w = stand, stand["world"]
    r = tb(s, "fill", "Add a secret", "--page", "/settings/secrets", "--open", "Add a secret",
           "--set", "Name=stand-operator", "--key", "Value=operator", "--submit", "Save")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-1] == "secret:stand-operator:set" and w.secrets_visits == 2, (w.pressed, w.secrets_visits)
    assert OPERATOR not in r.stdout + r.stderr
    assert not list((s["run"] / "browser").glob("*fill-elsewhere*"))
    # A page the gateway does not show is refused before anything is typed.
    r = tb(s, "fill", "Add a secret", "--page", "/fixture/elsewhere-always", "--set", "Name=x")
    assert r.returncode != 0 and "asked for /fixture/elsewhere-always, the gateway shows /chat" in r.stderr, r.stderr
    assert "nothing was filled" in r.stderr
    r = tb(s, "press", "x", "--page", "/fixture/elsewhere-always")
    assert r.returncode != 0 and "nothing was pressed" in r.stderr, r.stderr
    no_leak(s)


@needs_browser
def test_fill_that_lands_elsewhere_once_opens_its_page_again_and_fills_it(stand):
    """#454 item 6: once on another page, fill opens the asked page once more, then fills."""
    s, w = stand, stand["world"]
    r = tb(s, "fill", "Repository", "--page", "/fixture/elsewhere-once", "--set", "Branch=main", "--submit", "Save")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-1] == "branch:main" and w.moves_twice >= 3, w.moves_twice
    assert "the page moved to /chat" in r.stdout and "opening the page once more" in r.stdout, r.stdout
    no_leak(s)


@needs_browser
def test_gl_accounts_connects_through_the_link_under_start_the_factory(stand):
    """#454 item 3: a factory gateway shows "Start the factory" at #/connect; gl-accounts opens the
    dialog with its "Connect a repository" link, then connects and goes on as before."""
    s, w = stand, stand["world"]
    w.factory_choice = True
    r = tb(s, "gl-accounts", "--repo", "grp/new", "--host", "gitlab.example")
    assert r.returncode == 0, r.stderr
    assert w.connected == [("https://gitlab.example/grp/new", OPERATOR)]
    assert "pressed 'Connect a repository' under \"Start the factory\"" in r.stdout and "connected grp/new" in r.stdout
    no_leak(s)


@needs_browser
def test_approvers_types_the_logins_and_saves_them(stand):
    """#454 item 4: "Who approves merges", an inline field of the Setup page."""
    s, w = stand, stand["world"]
    r = tb(s, "approvers", "--repo", "grp/calc", "--host", "gitlab.example", "ee-operator", "trial-reviewer")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-1] == "approvers:gitlab:gitlab.example:grp/calc:ee-operator, trial-reviewer", w.pressed
    assert "approvers of grp/calc: ee-operator, trial-reviewer" in r.stdout
    assert "approvers takes one or more logins" in tb(s, "approvers", "--repo", "grp/calc").stderr
    r = tb(s, "approvers", "--repo", "grp/calc", "--host", "gitlab.example", "bad!name")
    assert r.returncode == 1 and "approvers takes one or more logins" in r.stderr
    r = tb(s, "approvers", "--repo", "grp/calc", "--host", "gitlab.example", "nobody-here")
    assert r.returncode == 1 and "the page refused the approvers: No such user: nobody-here" in r.stderr, r.stderr
    assert "approvers needs --repo <path>" in tb(s, "approvers", "x").stderr
    no_leak(s)


@needs_browser
def test_add_crew_adds_a_crew_with_the_editor(stand):
    """#454 item 5: "Add a crew", the editor's Name, "Create Crew"."""
    s, w = stand, stand["world"]
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Andromeda")
    assert r.returncode == 0, r.stderr
    # #509: done once the page made the new crew's account, not when the editor closed.
    assert w.pressed[-2:] == ["crew:Andromeda", "crew-account:Andromeda"], w.pressed
    assert "added crew Andromeda to grp/calc" in r.stdout and "crew Andromeda: its account is made" in r.stdout
    assert "crews-change" not in w.pressed
    assert "add-crew needs --name <name>" in tb(s, "add-crew", "--repo", "grp/calc").stderr
    no_leak(s)


@needs_browser
def test_add_crew_on_a_done_crews_line_presses_change_first(stand):
    """#491: once the Crews line is done, "Add a crew" is behind that line's "Change"."""
    s, w = stand, stand["world"]
    w.crews_line = "done"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 0, r.stderr
    assert w.pressed == ["crews-change", "crew:Lyra", "crew-account:Lyra"], w.pressed
    assert "added crew Lyra to grp/calc" in r.stdout
    no_leak(s)


PROMPT = "Read the factory section of AGENTS.md and factory.yml before you start."
TRIAGE = {"id": "c_t", "name": "Triage", "labels": ["!tier::*", "||", "factory::for_triage"],
          "extra_prompt": "This is a triage crew: its instructions are a file on the default branch.",
          "created_at": "2026-11-29T12:00:00Z"}


@needs_browser
def test_add_crew_after_go_live_gives_the_new_crew_the_first_crews_scope_and_prompt(stand):
    """#523 (!552): after go-live the editor made Vega with no scope and no prompt, while Lyra had
    `tier::1 || tier::2` and the factory prompt. The new crew gets Lyra's, not the triager's."""
    s, w = stand, stand["world"]
    w.crews_line = "done"
    w.crews = [TRIAGE, {"id": "c_l", "name": "Lyra", "labels": ["tier::1", "||", "tier::2"],
                        "extra_prompt": PROMPT, "created_at": "2026-11-29T12:30:00Z"}]
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Vega")
    assert r.returncode == 0, r.stderr
    vega = next(c for c in w.crews if c["name"] == "Vega")
    assert vega["labels"] == ["tier::1", "||", "tier::2"] and vega["extra_prompt"] == PROMPT, vega
    assert w.crew_puts == [{"owner": "grp", "repo": "calc", "provider": "gitlab", "host": "gitlab.example",
                            "id": vega["id"], "labels": ["tier::1", "||", "tier::2"], "extra_prompt": PROMPT}]
    assert "crew Vega: the scope and factory prompt of crew Lyra" in r.stdout
    assert w.pressed == ["crews-change", "crew:Vega", "crew-account:Vega"], w.pressed
    no_leak(s)


@needs_browser
def test_add_crew_before_go_live_leaves_the_scope_to_go_live(stand):
    """#523: before go-live no work crew has a scope (the triager's is not one): the kit adds none."""
    s, w = stand, stand["world"]
    w.crews = [TRIAGE]
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 0, r.stderr
    assert w.crew_puts == [] and "scope and factory prompt" not in r.stdout
    assert next(c for c in w.crews if c["name"] == "Lyra")["labels"] == []


@needs_browser
def test_add_crew_after_go_live_creates_the_missing_crew_account_first(stand):
    """#509 (!531): after go-live a crew added before it (Altair) had no account, so the Crews
    line stayed open with neither "Add a crew" nor "Change", only "Create its account". The
    command presses it, then the line's "Change", then adds the second work crew."""
    s, w = stand, stand["world"]
    w.crews_line = "open"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 0, r.stderr
    assert w.pressed == ["crew-accounts:Altair", "crews-change", "crew:Lyra", "crew-account:Lyra"], w.pressed
    assert "pressed the Crews line's create button for the crews without an account" in r.stdout
    assert "crew Lyra: its account is made" in r.stdout
    no_leak(s)


@needs_browser
def test_add_crew_presses_create_its_account_when_the_page_did_not_start_it(stand):
    """#509: a new crew whose account the page did not start making: the line's one button."""
    s, w = stand, stand["world"]
    w.crew_account = "button"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 0, r.stderr
    assert w.pressed == ["crew:Lyra", "crew-accounts:Lyra"], w.pressed
    assert "pressed the Crews line's create button for crew Lyra" in r.stdout
    out = r.stdout
    assert out.index("pressed the Crews line's create button") < out.index("crew Lyra: its account is made")
    no_leak(s)


@needs_browser
def test_add_crew_is_not_stopped_by_a_failure_box_of_another_line(stand):
    """#509: the accounts line's own "cannot create" box is not the crews' account."""
    s, w = stand, stand["world"]
    w.other_line_failed = True
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 0, r.stderr
    assert w.pressed[-2:] == ["crew:Lyra", "crew-account:Lyra"], w.pressed


@needs_browser
def test_add_crew_after_go_live_fails_when_the_missing_accounts_are_not_made(stand):
    s, w = stand, stand["world"]
    w.crews_line, w.crew_run_fails = "open", True
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra")
    assert r.returncode == 1
    assert "the gateway did not create the accounts of the crews without one: GitLab said: 403 Forbidden" in r.stderr, r.stderr
    assert w.pressed == ["crew-accounts:Altair"], w.pressed


@needs_browser
def test_add_crew_on_github_does_not_wait_for_an_account(stand):
    """#509: the wait is GitLab's; a GitHub crew's App comes from its own pass (`gh-app`)."""
    s, w = stand, stand["world"]
    w.crew_account = "never"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "github.com", "--name", "Lyra", env={"TRIAL_WAIT_SECS": "4"})
    assert r.returncode == 0, r.stderr
    assert w.pressed == ["crew:Lyra"] and "its account is made" not in r.stdout


@needs_browser
def test_add_crew_fails_when_the_new_crew_gets_no_account(stand):
    """#509: the crew is added but its account never comes: a failure, with what the line says."""
    s, w = stand, stand["world"]
    w.crew_account = "never"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra", env={"TRIAL_WAIT_SECS": "4"})
    assert r.returncode == 1
    assert "crew Lyra has no account of its own: the Crews line is todo" in r.stderr, r.stderr
    assert "A crew without an account of its own cannot start." in r.stderr
    w.crew_account = "failed"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Vega")
    assert r.returncode == 1
    assert "the gateway did not create the account of crew Vega: GitLab refused the token: 403 Forbidden" in r.stderr, r.stderr


@needs_browser
def test_add_crew_on_an_open_crews_line_without_a_button_fails_with_a_clear_line(stand):
    """#509: an open Crews line that offers only the paste field: the failure line says so."""
    s, w = stand, stand["world"]
    w.crews_line = "paste"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra", env={"TRIAL_WAIT_SECS": "4"})
    assert r.returncode == 1
    assert ('the Setup page of grp/calc shows no "Add a crew": its Crews line is open (todo), a crew has no '
            'account and the line has no button that creates it') in r.stderr, r.stderr
    assert w.pressed == []


@needs_browser
def test_add_crew_without_the_button_or_change_fails_with_a_clear_line(stand):
    s, w = stand, stand["world"]
    w.crews_line = "none"
    r = tb(s, "add-crew", "--repo", "grp/calc", "--host", "gitlab.example", "--name", "Lyra", env={"TRIAL_WAIT_SECS": "4"})
    assert r.returncode == 1
    assert 'the Setup page of grp/calc shows no "Add a crew", and no "Change" on its Crews line' in r.stderr, r.stderr
    assert w.pressed == []


@needs_browser
def test_needs_you_chat_opens_the_rows_chat_and_say_and_read_work_in_it(stand):
    """#491: "Open a chat" on the "Needs you" row of an issue; the chat it opens becomes this gateway's."""
    s = stand
    r = tb(s, "needs-you-chat", "--repo", "ee-trial/trial-1", "--issue", "12", "--host", "stand.example")
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == 'opened the chat of the "Needs you" row of #12'
    assert s["world"].pressed == ["row-chat-12"]
    assert "#/overview/needs-you?repo=gitlab:stand.example:ee-trial/trial-1" in s["world"].seen
    assert (s["run"] / "browser" / f"chat-{s['port']}").read_text() == "/chat/route-12?sid=route"
    assert tb(s, "say", "what does it wait for").returncode == 0
    r = tb(s, "read")
    assert r.returncode == 0 and r.stdout.strip() == "pong", r.stderr
    assert s["world"].chats == ["/chat/route-12?sid=route"] * 3
    no_leak(s)


@needs_browser
@pytest.mark.parametrize("state,issue,said", [
    ("refused", "12", "the row of #12 did not open the chat: The chat could not be opened."),
    ("ok", "13", 'the "Needs you" list of ee-trial/trial-1 shows no row of #13 with "Open a chat"'),
    ("empty", "12", 'the "Needs you" list of ee-trial/trial-1 shows no row with "Open a chat"'),
])
def test_a_needs_you_chat_that_does_not_open_fails_with_its_reason(stand, state, issue, said):
    s = stand
    s["world"].needs_you = state
    r = tb(s, "needs-you-chat", "--repo", "ee-trial/trial-1", "--issue", issue, "--host", "stand.example",
           env={"TRIAL_WAIT_SECS": "4"})
    assert r.returncode == 1 and said in r.stderr, r.stderr
    assert s["world"].pressed == (["row-chat-12"] if state == "refused" else [])
    assert not (s["run"] / "browser" / f"chat-{s['port']}").exists()


def test_needs_you_chat_needs_the_repository_and_the_issue(stand):
    assert "needs-you-chat needs --repo" in tb(stand, "needs-you-chat", "--issue", "12").stderr
    assert "needs-you-chat needs --issue" in tb(stand, "needs-you-chat", "--repo", "ee-trial/trial-1").stderr
    assert "needs-you-chat needs --issue" in tb(stand, "needs-you-chat", "--repo", "ee-trial/trial-1", "--issue", "x").stderr


@needs_browser
def test_gl_accounts_ends_when_the_rows_go_with_the_last_account(stand):
    """Item 6: the block drops the rows once every account exists; that is done, at once."""
    import time as t
    stand["world"].vanish = True
    start = t.monotonic()
    r = tb(stand, "gl-accounts", "--repo", "grp/calc")
    assert r.returncode == 0, r.stderr
    assert t.monotonic() - start < 60
    assert r.stdout.split() == ["automation:", "done", "merger:", "done", "triager:", "done"]


@needs_browser
def test_gl_accounts_connects_a_repository_that_is_not_connected_first(stand):
    """Item 6: "Connect it first" is done by the command: the dialog, the person's key."""
    s, w = stand, stand["world"]
    r = tb(s, "gl-accounts", "--repo", "grp/fresh", "--host", "gitlab.example")
    assert r.returncode == 0, r.stderr
    assert w.connected == [("https://gitlab.example/grp/fresh", OPERATOR)] and w.created
    assert r.stdout.splitlines()[0] == "connected grp/fresh"
    assert OPERATOR not in r.stdout + r.stderr
    no_leak(s)
    w.connected.clear()
    r = tb(s, "gl-accounts", "--repo", "grp/other")
    assert r.returncode == 1 and "neither --host nor GITLAB_URL" in r.stderr and not w.connected


@needs_browser
def test_gl_accounts_presses_allow_this_address_for_a_new_gitlab(stand):
    """#303 item 3: a GitLab the gateway does not allow yet shows "Allow this address" in "Connect a
    repository"; gl-accounts pressed nothing and waited for Connect until it gave up."""
    s, w = stand, stand["world"]
    w.needs_allow = True
    r = tb(s, "gl-accounts", "--repo", "grp/fresh", "--host", "gitlab.example")
    assert r.returncode == 0, r.stderr
    assert w.allowed == 1 and w.connected == [("https://gitlab.example/grp/fresh", OPERATOR)]
    assert "pressed 'Allow this address' for https://gitlab.example" in r.stdout
    no_leak(s)


@needs_browser
def test_a_named_shot_keeps_the_hash_and_waits_for_the_page_to_load(stand):
    """Item 3: the `#` part names the Setup page; the loading frame is never the picture."""
    base = f"http://127.0.0.1:{stand['port']}"
    r = tb(stand, "--forge", "gitlab", "shot", f"{base}/apps/issue-radar-ee#/setup", "setup-page")
    assert r.returncode == 0, r.stderr
    assert "#/setup" in stand["world"].seen
    assert stand["world"].schedule == 0
    # A page that never leaves its loading frame is never the picture.
    env = {**stand["env"], "TRIAL_WAIT_SECS": "5"}
    r = subprocess.run([sys.executable, str(SCRIPT), "--run", str(stand["run"]), "--root", str(stand["root"]),
                        "--port", str(stand["port"]), "--forge", "gitlab", "shot",
                        f"{base}/apps/issue-radar-ee#/stuck", "stuck"], capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 1 and "still shows its loading frame" in r.stderr, r.stderr
    assert sorted(p.name for p in (stand["run"] / "shots-gitlab").iterdir()) == ["01-setup-page.png"]


@needs_browser
def test_a_named_shot_waits_for_its_pages_mark_and_refuses_another_page(stand):
    """#303 item 7: `shot` of a page saved its loading frame or another page under the picture's
    name. It waits for the page's own mark, and refuses when the page shown is not the asked one."""
    base = f"http://127.0.0.1:{stand['port']}"
    env = {**stand["env"], "TRIAL_WAIT_SECS": "8"}
    run = lambda where, name: subprocess.run(
        [sys.executable, str(SCRIPT), "--run", str(stand["run"]), "--root", str(stand["root"]), "--port",
         str(stand["port"]), "--forge", "gitlab", "shot", f"{base}/apps/issue-radar-ee{where}", name],
        capture_output=True, text=True, timeout=120, env=env)
    r = run("#/setup?never=1", "no-mark")
    assert r.returncode == 1 and "did not show its page" in r.stderr, r.stderr
    r = run("#/setup?moves=1", "moved")
    assert r.returncode == 1 and "the page shown is" in r.stderr and "#/issues" in r.stderr, r.stderr
    assert not (stand["run"] / "shots-gitlab").exists() or not list((stand["run"] / "shots-gitlab").iterdir())


@needs_browser
def test_a_page_that_moves_away_once_is_opened_again(stand):
    """dashboard(): something that sends the first visit elsewhere (a welcome, a tour) does not
    make the picture of that other page."""
    base = f"http://127.0.0.1:{stand['port']}"
    r = tb(stand, "--forge", "gitlab", "shot", f"{base}/fixture/moves-once", "asked-page")
    assert r.returncode == 0, r.stderr
    assert stand["world"].schedule == 1 and "moves-landed" in stand["world"].seen


def test_a_picture_with_a_region_is_of_that_part_only(tmp_path):
    """#267: a picture whose entry in the trial's list names a region is taken of that region's
    element (browser_pages.REGIONS); every other picture of the whole 1440x900 view."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    calls = []

    class Element:
        def screenshot(self, path):
            calls.append(("region", path))

    class Locator:
        def __init__(self, sel):
            calls.append(("locator", sel))
            self.first = Element()

    class Page:
        def locator(self, sel):
            return Locator(sel)

        def screenshot(self, path, full_page):
            calls.append(("page", path, full_page))

    tbm.capture(Page(), tmp_path / "01-start-accounts.png", "start-accounts")
    assert calls == [("locator", tbm.P.REGIONS["repo-setup"]), ("region", str(tmp_path / "01-start-accounts.png"))]
    calls.clear()
    tbm.capture(Page(), tmp_path / "02-start-chat.png", "start-chat")
    assert calls == [("page", str(tmp_path / "02-start-chat.png"), False)]
    assert tbm.picture_region("start-accounts") == '[data-testid="ee-repo-setup"]'
    assert tbm.picture_region("start-chat") == ""


def test_a_picture_of_a_buttons_result_presses_it_in_the_same_page(tmp_path):
    """Review of !332: the result of "Verify the repository" is not kept, so the named picture
    `setup-verified` presses it in its own page session and waits for "Every role checks out"
    before the picture. A result that never shows gives no picture; other pictures press nothing."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    calls = []

    class Element:
        def __init__(self, sel, shows=True):
            self.sel, self.shows = sel, shows

        def click(self):
            calls.append(("click", self.sel))

        def wait_for(self, state, timeout):
            calls.append(("wait", self.sel, state))
            if not self.shows:
                raise TimeoutError(self.sel)

        def scroll_into_view_if_needed(self):
            calls.append(("scroll", self.sel))

    class Page:
        def __init__(self, shows=True):
            self.shows = shows

        def locator(self, sel):
            class L:
                first = Element(sel, self.shows)
            return L()

        def wait_for_load_state(self, *a, **k):
            pass

    button, done = tbm.P.BEFORE["setup-verified"]
    assert button == '[data-testid="ee-verify-run"]' and done == '[data-testid="ee-verify-ok"]'
    tbm.before_picture(Page(), "setup-verified")
    assert calls == [("click", button), ("wait", done, "visible"), ("scroll", done)]
    calls.clear()
    tbm.before_picture(Page(), "setup-green")
    assert calls == []
    with pytest.raises(tbm.Fail, match="did not show"):
        tbm.before_picture(Page(shows=False), "setup-verified", timeout_ms=1)
    # Every entry names a picture of the trial's list.
    names = {e[0] for entries in tbm_pictures().values() for e in entries}
    assert set(tbm.P.BEFORE) <= names


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_the_picture_flow_presses_before_it_captures(tmp_path, monkeypatch):
    """Review of !332: picture() for `setup-verified` presses Verify the repository before the
    key check and the capture, in the same page; for another picture it presses nothing."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    calls = []

    class Element:
        def __init__(self, sel):
            self.sel = sel

        def click(self):
            calls.append(("click", self.sel))

        def wait_for(self, state, timeout):
            calls.append(("wait", self.sel))

        def scroll_into_view_if_needed(self):
            pass

    class Page:
        url = "http://127.0.0.1:5490/#/setup"

        def locator(self, sel):
            class L:
                first = Element(sel)
            return L()

        def set_viewport_size(self, size):
            pass

        def emulate_media(self, color_scheme):
            pass

        def wait_for_load_state(self, *a, **k):
            pass

        def inner_text(self, sel, timeout):
            calls.append(("text",))
            return "Every role checks out."

        def get_by_text(self, pattern):
            class Frames:     # no loading frame shows
                @staticmethod
                def all():
                    return []
            return Frames()

        def close(self):
            pass

    page = Page()

    class Gw:
        base = "http://127.0.0.1:5490"

    class Br:
        gw = Gw()
        run = tmp_path
        video = None

        def dashboard(self, path):
            calls.append(("open", path))
            return page

    monkeypatch.setattr(tbm, "picture_target", lambda url, name, forge, gw: "http://127.0.0.1:5490")
    monkeypatch.setattr(tbm, "_keys", lambda: [])
    monkeypatch.setattr(tbm, "capture", lambda p, dest, name: (calls.append(("capture", p is page, dest.name)),
                                                               dest.write_bytes(b"png")))
    assert tbm.picture(Br(), "http://127.0.0.1:5490/#/setup", "setup-verified", "gitlab") == 0
    button, done = tbm.P.BEFORE["setup-verified"]
    mark = tbm.P.PAGE_MARKS["#/setup"]   # #303 item 7: the Setup page's own mark first
    # #458: the page's mark once more right before the picture, after the press and the resize.
    assert calls == [("open", "/#/setup"), ("wait", mark), ("click", button), ("wait", done), ("wait", mark),
                     ("text",), ("capture", True, "01-setup-verified.png")]
    calls.clear()
    assert tbm.picture(Br(), "http://127.0.0.1:5490/#/setup", "setup-green", "gitlab") == 0
    assert [c[0] for c in calls] == ["open", "wait", "wait", "text", "capture"]


@pytest.mark.parametrize("shown, saved", [("https://gitlab.stand.invalid/users/sign_in", False),
                                          ("https://gitlab.stand.invalid/ee-trial/trial-1/-/issues/1", True)])
def test_a_picture_of_the_code_hosts_sign_in_page_is_refused_and_another_keeps_its_address(
        tmp_path, monkeypatch, shown, saved):
    """#458, review of !485: the code host shows its sign-in page in place of the page asked: no
    picture and no address file; a page of its own: the picture and its address beside it."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)

    class Page:
        url = shown

        def goto(self, url, wait_until):
            pass

        def wait_for_load_state(self, *a, **k):
            pass

        def set_viewport_size(self, size):
            pass

        def emulate_media(self, color_scheme):
            pass

        def inner_text(self, sel, timeout):
            return "a page"

        def get_by_text(self, pattern):
            class Frames:
                @staticmethod
                def all():
                    return []
            return Frames()

        def close(self):
            pass

    class Ctx:
        @staticmethod
        def new_page():
            return Page()

    class Br:
        gw = None
        run = tmp_path
        video = None
        ctx = Ctx()

    monkeypatch.setattr(tbm, "picture_target", lambda url, name, forge, gw: "https://gitlab.stand.invalid")
    monkeypatch.setattr(tbm, "_keys", lambda: [])
    monkeypatch.setattr(tbm, "capture", lambda p, dest, name: dest.write_bytes(b"png"))
    url = "https://gitlab.stand.invalid/ee-trial/trial-1/-/issues/1"
    d = tmp_path / "shots-gitlab"
    if saved:
        assert tbm.picture(Br(), url, "issue-claimed", "gitlab") == 0
        assert (d / "01-issue-claimed.png").read_bytes() == b"png"
        assert (d / "01-issue-claimed.url").read_text() == shown + "\n"
    else:
        with pytest.raises(tbm.Fail) as e:
            tbm.picture(Br(), url, "issue-claimed", "gitlab")
        assert "shows its sign-in page" in str(e.value)
        assert not list(d.glob("*")) if d.exists() else True


@pytest.mark.repo_wide   # #495: reads the real testenv/
def test_shot_signs_in_once_on_gitlabs_form_and_saves_the_page_behind_it(tmp_path, monkeypatch):
    """#459, done when: a stub of GitLab's sign-in form. The first picture of a code host page
    signs in as the person with <run>/also/person-password and saves the page behind it; the
    second needs no sign-in; the password is in no saved file but also/person-password."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_browser", SCRIPT)
    tbm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tbm)
    gl = "https://gitlab.stand.invalid"
    password = "Pw-of-the-person-0123456789"
    monkeypatch.setenv("GITLAB_URL", gl)
    monkeypatch.setenv("PERSON_LOGIN", "ee-operator")
    (tmp_path / "also").mkdir(mode=0o700)
    (tmp_path / "also" / "person-password").write_text(password + "\n")
    os.chmod(tmp_path / "also" / "person-password", 0o600)
    session = {"signed_in": False}
    filled, events = {}, []

    class Loc:
        def __init__(self, page, sel):
            self.page, self.sel = page, sel

        def count(self):
            return 1 if (self.sel == tbm.P.GL_SIGNIN_PASSWORD and not session["signed_in"]
                         and self.page.url.endswith("/users/sign_in")) else 0

        @property
        def first(self):
            return self

        def click(self):
            ok = filled.get(tbm.P.GL_SIGNIN_LOGIN) == "ee-operator" and filled.get(tbm.P.GL_SIGNIN_PASSWORD) == password
            session["signed_in"] = ok
            events.append(("submit", ok))
            self.page.url = self.page.want if ok else self.page.url

    class Page:
        def __init__(self):
            self.url, self.want = "", ""

        def goto(self, url, wait_until):
            self.want = url
            self.url = url if session["signed_in"] else f"{gl}/users/sign_in"
            events.append(("goto", self.url))

        def locator(self, sel):
            return Loc(self, sel)

        def fill(self, sel, value):
            filled[sel] = value

        def wait_for_load_state(self, *a, **k):
            pass

        def wait_for_timeout(self, ms):
            pass

        def set_viewport_size(self, size):
            pass

        def emulate_media(self, color_scheme):
            pass

        def inner_text(self, sel, timeout):
            return "Issue 1 claimed" if session["signed_in"] else "Sign in"

        def get_by_text(self, pattern):
            class Frames:
                @staticmethod
                def all():
                    return []
            return Frames()

        def close(self):
            pass

    class Ctx:
        @staticmethod
        def new_page():
            return Page()

    class Br:
        gw = None
        run = tmp_path
        video = None
        ctx = Ctx()
        filled = False

        def save(self, page, tag, shot=True):
            (tmp_path / "pages").mkdir(exist_ok=True)
            (tmp_path / "pages" / f"{tag}.txt").write_text(page.inner_text("body", 1000))

    monkeypatch.setattr(tbm, "picture_target", lambda url, name, forge, gw: gl)
    monkeypatch.setattr(tbm, "_keys", lambda: [])
    monkeypatch.setattr(tbm, "capture", lambda p, dest, name: dest.write_text(p.inner_text("body", 1000)))
    br = Br()
    assert tbm.picture(br, f"{gl}/ee-trial/trial-1/-/issues/1", "issue-claimed", "gitlab") == 0
    assert br.filled is True and ("submit", True) in events
    shots = tmp_path / "shots-gitlab"
    assert (shots / "01-issue-claimed.png").read_text() == "Issue 1 claimed"
    assert (shots / "01-issue-claimed.url").read_text().strip() == f"{gl}/ee-trial/trial-1/-/issues/1"
    # The second picture: the session is kept, no sign-in.
    events.clear()
    assert tbm.picture(br, f"{gl}/ee-trial/trial-1/-/merge_requests/2", "mr-summary", "gitlab") == 0
    assert not [e for e in events if e[0] == "submit"]
    # The password is in no file of the run but also/person-password.
    holders = [p for p in tmp_path.rglob("*") if p.is_file() and password in p.read_text(errors="ignore")]
    assert holders == [tmp_path / "also" / "person-password"], holders


def test_the_gitlab_password_is_typed_only_on_the_stands_gitlab(tmp_path, monkeypatch):
    """#459: a sign-in page of another origin gets no password."""
    tbm = _module()
    monkeypatch.setenv("GITLAB_URL", "https://gitlab.stand.invalid")

    class Page:
        url = "https://evil.invalid/users/sign_in"

        def locator(self, sel):
            class L:
                @staticmethod
                def count():
                    return 1
            return L()

    class Br:
        run = tmp_path
        filled = False
    assert tbm.gl_sign_in(Br(), Page()) is False and Br.filled is False
    with pytest.raises(tbm.Fail) as e:
        tbm.person_password(tmp_path)
    assert "gitlab_person_password_file" in str(e.value)


def tbm_pictures():
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_pictures", SCRIPT.parent / "checks" / "pictures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PICTURES

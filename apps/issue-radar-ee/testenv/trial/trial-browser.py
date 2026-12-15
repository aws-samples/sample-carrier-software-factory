"""The person's browser in a life-cycle trial (docs/designs/lifecycle-stand.md, step 6).

    trial-browser.py [--run <run>] (--root <E2E_ROOT> --port <n> | --home <factory home> [--port <n>]
                     [--user-home <dir>]) <command> [args]

Commands:
    say <text>                        type into the chat, wait until the answer stopped streaming
                                      (a new last assistant message: the page keeps only a window
                                      of the chat, so messages are not counted, #464)
    read                              print the agent's last answer
    press <text> [--page <path>]      press the button or link named <text> (the whole name; the
                                      newest when several): on the chat of this gateway (an
                                      approval card), or on the gateway's page <path> ("New product
                                      on the factory", "Add a crew"); a chat it opens becomes the
                                      chat of this gateway
    press --until-idle <text>         in one browser, press every card named <text> in the chat as
                                      it comes, until the agent's turn is over (no card left and
                                      the answer finished)
    fill <dialog> [--open <button>] [--page <path>] [--set <field>=<text>]... [--key <field>=<name>]...
                     [--submit <button>]
                                      fill the dialog named <dialog> on the gateway's page <path>
                                      (opened by pressing <button> when it is not open): --set
                                      types text, --key one of the person's keys (as type-key; never
                                      printed); then press <button> in the dialog
    open-next                         follow the next address the agent opened (<run>/opened)
    type-key <field> --secret <name> [--submit <button>]
                                      fill a field of the page open-next opened with one of the
                                      person's own keys: operator (the GitLab person's token, of
                                      $STAND/secrets.yaml) or github-token (token of github.yaml);
                                      only on the gateway's own origin, its form sending there
    gl-accounts --repo <path> [--host <h>]
                                      the GitLab accounts link: "Create the accounts for me", then
                                      wait until every role's account is made (done as soon as no
                                      account is left to make); a repository not connected on the
                                      gateway is connected first ("Connect a repository", the
                                      person's operator key, https://<host> or GITLAB_URL; on a
                                      factory gateway through the link under "Start the factory")
    approvers --repo <path> [--host <h>] <login>...
                                      "Who approves merges" on the repository's Setup page: type
                                      the logins, press Save, wait until it is saved (#454)
    add-crew --repo <path> [--host <h>] --name <name>
                                      "Add a crew" on the repository's Setup page: the crew
                                      editor's Name, then "Create Crew" (#454); once the Crews
                                      line is done, its "Change" first (#491); a Crews line
                                      open for a crew without an account, its "Create its
                                      account" first; on GitLab done once the new crew has
                                      its account (the line is done again, #509); after
                                      go-live the new crew gets the first work crew's scope
                                      and factory prompt (#523)
    gh-app --repo <path> [--host <h>] the GitHub App pass: each App created and installed on the
                                      repository, signed in to github.com as the test account;
                                      each App goes to <run>/made.jsonl
    gh-app-delete <slug>              delete one App on its settings page (no gateway needed)
    shot <http://127.0.0.1:<port>/>   the screenshot of the application under test on this machine
    --forge gitlab|github shot <address> <name>
                                      a named picture of the run (#256): a page of the gateway
                                      (--root/--port or --home) as the signed-in person, or of the
                                      code host, at 1440x900 in the light theme, saved as
                                      <run>/shots-<forge>/NN-<name>.png; refused when the address
                                      or the page shows a one-time link or a key;
                                      a picture the trial's list gives a region is of that part
                                      of the page only (#267)
                                      (operation 1, it#c3; no gateway needed); prints its path
    design --repo <path> --issue <n> [--host <h>]
                                      the issue's page: press the button of its design chat
                                      ("Design in chat", "Open the design chat") and wait until
                                      the chat is open; it becomes the chat of this gateway, so
                                      say and read work in it (#457)
    hand-over --repo <path> --issue <n> [--host <h>]
                                      the issue's page: press "Hand over to the factory" and wait
                                      until the page says the steps were filed; prints one line
                                      per step, and say and read go back to the chat they used
                                      before design (the start's chat) (#457)
    needs-you-chat --repo <path> --issue <n> [--host <h>]
                                      the "Needs you" list of the Overview: press "Open a chat" on
                                      the row of issue <n> and wait until the chat is open; it
                                      becomes the chat of this gateway, as with press (#491)
    use-factory --repo <path> --host <h>
                                      "Use the factory's merger" on the repository's Setup page:
                                      print the plan, press "Change it", wait until it is changed
    film [--forge gitlab|github]      join the run's videos, in step order, into
                                      <run>/video-<forge>/trial.webm (every video-* folder without
                                      --forge), sped up to at most five minutes (#454) and made
                                      again at 25 frames a second with Playwright's ffmpeg when
                                      that is smaller; prints its path, size, length and speed.
                                      A film over 20 MB is made again at a bit rate that fits,
                                      sped up or not; without Playwright's ffmpeg it fails (#458)

The video (#443): with TRIAL_VIDEO=1 (the default when Playwright's ffmpeg is installed) and the
forge known (--forge or TRIAL_FORGE), every command records the pages the person saw, 1440x900,
as <run>/video-<forge>/NN-<command>[-<step>].webm; --step <name> or TRIAL_STEP names the step
(lower-case letters, digits and hyphens). A command that handled a key or a one-time link
records nothing and leaves a line in <run>/video-<forge>/skipped.txt instead: type-key, a key
filled into a dialog or the GitHub sign-in, open-next of a sign-in link, a page that shows a
one-time link or a key, and every picture `shot` refuses. `shot` of the application under test
is not recorded.

One process per command, Playwright's Chromium, headless. Before it opens the dashboard it mints a
fresh link with `kirocrew token --port` in that gateway's environment, keeps it in memory and opens
it once. The browser's storage stays in <run>/browser/ (0700, its file 0600), so the next command
finds the same chat and github.com's session; each gateway of a run has its own chat
(<run>/browser/chat-<port>). The first-run tour is skipped on the gateway's origin before the
dashboard starts, and a page is read or pictured only once it no longer shows "Loading Issue Radar
EE". With --home and no --port the port is the home's config.json's, else the one install.sh
factory wrote for that home into ~/.issue-radar-ee/factories. Each page it acts on is saved as a screenshot and its
text under <run>/pages/ for the leak scan (it#k1). No key is printed, typed in the chat, put in an
address or saved in a page: a key is filled into its field only, and the screenshot of that field
is not taken while it holds the key. A key goes only into a page on the origin it belongs to,
checked right before it is filled: the gateway's for type-key, https://github.com for the GitHub
password and code. The addresses come from the agent under test.

Settings (environment): TRIAL_RUN (the run folder, for --run); STAND (the stand's host folder with
secrets.yaml, as testenv/e2e/env.sh); TRIAL_STAND (the stand folder with github.yaml, default
~/issue-radar-ee-stand); TRIAL_2FA (the command that prints the code, default `2fa`, run as
`<cmd> github`); TRIAL_WAIT_SECS (the longest wait for an answer or a page, default 900);
TRIAL_VIDEO (1 or 0), TRIAL_FORGE and TRIAL_STEP (the video, above).
TRIAL_BROWSER_GITHUB_URL (https://127.0.0.1:<port>) is for the tests: github.com is then that
server, and every other address off this machine is refused.

Exit 0: done; 1: it did not happen (the reason on stderr); 2: usage.
"""
from __future__ import annotations

import json
import math
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import browser_pages as P  # noqa: E402
import made  # noqa: E402

LINK = re.compile(r"https?://\S+?token=[^\s&]+")
SECRETS = {"operator": ("secrets", "operator"), "github-token": ("github", "token")}
APP_STATES_STOP = ("waiting_owner", "refused_all_repos", "refused_other_repo", "key_lost")


class Fail(Exception):
    """The command did not happen; the message says why and holds no secret."""


def wait_secs() -> float:
    v = os.environ.get("TRIAL_WAIT_SECS", "")
    return float(v) if re.fullmatch(r"\d+(\.\d+)?", v) else 900.0


# ---------------------------------------------------------------- files and secrets

def private_dir(p: Path) -> Path:
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, 0o700)
    return p


def write_private(p: Path, text: str) -> None:
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(p, 0o600)


def _tight(p: Path, mode: int) -> bool:
    return not (stat.S_IMODE(p.stat().st_mode) & ~mode & 0o777)


def yaml_value(path: Path, key: str) -> str:
    """One `key: value` line of a stand secret file, refused when the file or its folder is loose."""
    if not path.is_file():
        raise Fail(f"no {path.name} in the stand folder")
    if not _tight(path, 0o600) or not _tight(path.parent, 0o700):
        raise Fail(f"{path.name} or its folder is readable by others: 0600 and 0700 are needed")
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_.-]+)\s*:\s*(.*?)\s*$", line)
        if m and m.group(1) == key:
            raw = m.group(2)
            q = re.match(r"""^(["'])(.*)\1(\s+#.*)?$""", raw)
            # A quoted value is taken whole, a " #" in it included; a comment follows only an unquoted one.
            v = q.group(2) if q else re.sub(r"\s+#.*$", "", raw)
            if v:
                return v
    raise Fail(f"{path.name} has no {key}")


def stand_root() -> Path:
    return Path(os.environ.get("TRIAL_STAND") or Path.home() / "issue-radar-ee-stand")


def secret(name: str) -> str:
    if name not in SECRETS:
        raise Fail(f"no key named {name!r}: one of {', '.join(SECRETS)}")
    where, key = SECRETS[name]
    if where == "secrets":
        stand = os.environ.get("STAND", "")
        if not stand:
            raise Fail("STAND is not set: the stand's host folder with secrets.yaml")
        return yaml_value(Path(stand) / "secrets.yaml", key)
    return yaml_value(stand_root() / "github.yaml", key)


def github_login() -> tuple[str, str]:
    f = stand_root() / "github.yaml"
    return yaml_value(f, "login"), yaml_value(f, "password")


#: The person's GitLab password in the run (#459): made from `gitlab_person_password_file` of
#: stand.yaml (tester.md, "The token files"), 0600, a needle of it#k1; trial-clean deletes also/.
PERSON_PASSWORD = Path("also") / "person-password"


def person_password(run: Path) -> str:
    """The trial person's GitLab password, from <run>/also/person-password; never printed."""
    path = Path(run) / PERSON_PASSWORD
    if not path.is_file():
        raise Fail(f"no {PERSON_PASSWORD} in the run: make it from gitlab_person_password_file of stand.yaml "
                   "(tester.md, \"The token files\")")
    if not _tight(path, 0o600):
        raise Fail(f"{PERSON_PASSWORD} is readable by others: 0600 is needed")
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].strip():
        raise Fail(f"{PERSON_PASSWORD} is empty")
    return lines[0].strip()


def person_login() -> str:
    """The trial person's GitLab login: PERSON_LOGIN, else the stand's `ee-operator` (docs/stand.md)."""
    return os.environ.get("PERSON_LOGIN") or "ee-operator"


def run_keys(run: Path) -> list[str]:
    """The run's own secrets a picture may never show: the person's GitLab password (#459)."""
    try:
        return [person_password(run)]
    except Fail:
        return []


def totp() -> str:
    cmd = os.environ.get("TRIAL_2FA") or "2fa"
    try:
        r = subprocess.run([cmd, "github"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(f"`{cmd} github` did not run: {type(e).__name__}") from None
    codes = re.findall(r"\b\d{6}\b", r.stdout)
    if r.returncode != 0 or not codes:
        raise Fail(f"`{cmd} github` gave no code (exit {r.returncode})")
    return codes[-1]


# ---------------------------------------------------------------- the gateway

class Gateway:
    """Where the dashboard is and how its link is minted: --root (a throwaway gateway of
    install-gw.sh) or --home (a factory gateway, read under the HOME it runs with)."""

    def __init__(self, root: str = "", home: str = "", port: int = 0, user_home: str = ""):
        self.root, self.home, self.port = root, home, port
        if root:
            h = Path(root) / "home"
            self.kirocrew = h / ".local" / "bin" / "kirocrew"
            self.env = {"HOME": str(h), "USER": os.environ.get("USER", ""), "LANG": "en_US.UTF-8",
                        "PATH": f"{h}/open-shim:{h}/.local/bin:{h}/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                        "TMPDIR": f"{h}/tmp/", "KIROCREW_PORT": str(port),
                        "KIROCREW_PROFILE": os.environ.get("E2E_PROFILE", "standalone"), "KIRO_NO_AUTO_UPDATE": "1"}
        else:
            uh = user_home or str(Path(home).parent / "home")
            if not Path(uh).is_dir():
                uh = str(Path.home())
            self.env_home = uh
            if not port:
                self.port = port = self._port_of(Path(home))
            self.kirocrew = Path(f"{home}-core") / "bin" / "kirocrew"
            self.env = {"HOME": uh, "USER": os.environ.get("USER", ""), "LANG": "en_US.UTF-8",
                        "PATH": f"{home}-core/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                        "KIROCREW_HOME": home, "KIROCREW_PORT": str(port), "KIROCREW_VENV": f"{home}-core",
                        "KIRO_HOME": f"{home}/kiro", "KIRO_NO_AUTO_UPDATE": "1"}
        self.base = f"http://127.0.0.1:{self.port}"

    def _port_of(self, home: Path) -> int:
        """The factory gateway's port: dashboard.url of its config.json, else its line in the list
        `install.sh factory` keeps of the homes it made (``~/.issue-radar-ee/factories``, "<home>
        <port>"), under the gateway's HOME or this user's."""
        p = home / "config.json"
        m = re.search(r'"url"\s*:\s*"https?://(?:localhost|127\.0\.0\.1|\[::1\]):(\d+)',
                      p.read_text(encoding="utf-8") if p.exists() else "")
        if m:
            return int(m.group(1))
        want = os.path.realpath(home)
        for reg in dict.fromkeys((Path(self.env_home) / ".issue-radar-ee" / "factories",
                                  Path.home() / ".issue-radar-ee" / "factories")):
            for line in (reg.read_text(encoding="utf-8").splitlines() if reg.is_file() else []):
                parts = line.split()
                if len(parts) == 2 and parts[1].isdigit() and os.path.realpath(parts[0]) == want:
                    return int(parts[1])
        raise Fail("no --port, and neither the factory home's config.json nor ~/.issue-radar-ee/factories "
                   "names its port")

    def link(self) -> str:
        """A fresh one-use dashboard link; kept in memory only."""
        if not self.kirocrew.exists():
            raise Fail(f"no kirocrew of this gateway ({'--root' if self.root else '--home'})")
        try:
            r = subprocess.run([str(self.kirocrew), "token", "--port", str(self.port)], capture_output=True,
                               text=True, timeout=60, env=self.env)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Fail(f"kirocrew token did not run: {type(e).__name__}") from None
        found = LINK.findall(r.stdout)
        if not found:
            raise Fail(f"no dashboard link from `kirocrew token --port {self.port}` (exit {r.returncode})")
        tok = found[-1].rsplit("token=", 1)[1]
        return f"{self.base}/?token={tok}"


# ---------------------------------------------------------------- the browser

class Browser:
    def __init__(self, run: Path, gw: Gateway | None, video: "Video | None" = None):
        self.run, self.gw, self.video = run, gw, video
        self.dir = private_dir(run / "browser")
        self.state = self.dir / "state.json"
        self.pages = private_dir(run / "pages")
        #: A key went into a field in this process: no screenshot of a page that stopped after it.
        self.filled = False
        self._keys: list[str] | None = None

    def keys(self) -> list[str]:
        """The person's own keys, read once per command (_keys)."""
        if self._keys is None:
            self._keys = _keys()
        return self._keys

    def shows_secret(self, url: str, text: str) -> bool:
        return shows_secret(url, text, self.keys())

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        fake = urlsplit(os.environ.get("TRIAL_BROWSER_GITHUB_URL", ""))
        args = []
        if fake.hostname:
            if fake.scheme != "https" or fake.hostname != "127.0.0.1" or not fake.port:
                raise Fail("TRIAL_BROWSER_GITHUB_URL is https://127.0.0.1:<port> (the tests' fake github.com)")
            # The tests: github.com is the fake on this machine, redirects included.
            args.append(f"--host-resolver-rules=MAP github.com 127.0.0.1:{fake.port}")
        self._pw = sync_playwright().start()
        self._b = self._pw.chromium.launch(headless=True, args=args)
        kw = {"viewport": {"width": 1400, "height": 900}}
        if fake.hostname:
            kw["ignore_https_errors"] = True
        if self.state.exists():
            kw["storage_state"] = str(self.state)
        if self.video:
            kw["record_video_dir"] = str(self.video.staging())
            kw["record_video_size"] = dict(PICTURE_SIZE)
        self.ctx = self._b.new_context(**kw)
        self.ctx.set_default_timeout(30_000)
        if self.video:
            self.ctx.on("page", lambda pg: self.video.pages.append(pg.video))
        if self.gw:
            # The first-run tour moves the page and takes the first keystrokes: skipped as its end
            # would leave it, on this gateway's origin only, before the dashboard's script runs.
            self.ctx.add_init_script(
                "try { if (location.origin === %s) for (const k of %s) "
                "if (localStorage.getItem(k) === null) localStorage.setItem(k, '1') } catch (e) {}"
                % (json.dumps(origin(self.gw.base)), json.dumps(list(P.ONBOARDED_KEYS))))
        if fake.hostname:
            # ... and nothing else leaves this machine.
            self.ctx.route(re.compile(r"^https?://(?!127\.0\.0\.1[:/]|localhost[:/]|github\.com/)"),
                           lambda route: route.abort())
        return self

    def __exit__(self, exc_type, *exc):
        try:
            if exc_type is not None:
                for pg in self.ctx.pages:  # what the person would have seen when it stopped
                    try:
                        self.save(pg, "stopped", shot=not self.filled)
                    except Exception:  # noqa: BLE001 - a page that cannot be saved
                        pass
            self.ctx.storage_state(path=str(self.state))
            os.chmod(self.state, 0o600)
        finally:
            try:
                if self.video:
                    self._video_check()
                    self.ctx.close()    # Playwright writes a page's video when its context closes
                    self.video.saved()
            finally:
                self._b.close()
                self._pw.stop()
                if self.video:
                    self.video.finish()

    def _video_check(self) -> None:
        """A key went into a field, or a page still open shows a one-time link or a key: no video."""
        if self.filled:
            self.video.refuse("a key was typed into a field")
        for pg in self.ctx.pages:
            try:
                text = pg.inner_text("body", timeout=2000)
            except Exception:  # noqa: BLE001 - a page with no text
                text = ""
            if self.shows_secret(pg.url, text):
                self.video.refuse("a page showed a one-time link or a key")

    def dashboard(self, path: str = P.CHAT_PATH, steady: float = 0):
        """The dashboard signed in with a fresh link, then *path*; what a fresh home shows first closed.
        With *steady* (seconds), the page must also stay at *path* that long once it has loaded:
        a dashboard page can move the browser on after it went quiet (#442, item 4)."""
        if not self.gw:
            raise Fail("this command needs the gateway: --root and --port, or --home")
        page = self.ctx.new_page()
        page.goto(self.gw.link(), wait_until="domcontentloaded")
        settle(page)
        self.close_overlays(page)
        target = self.gw.base + path
        page.goto(target, wait_until="domcontentloaded")
        settle(page)
        self.close_overlays(page)
        if not same_place(page.url, target):
            # Something that opened first (a tour, a welcome) moved the page: the asked one again.
            page.goto(target, wait_until="domcontentloaded")
            settle(page)
            self.close_overlays(page)
        loaded(page)
        if steady and same_place(page.url, target):
            try:
                page.wait_for_url(lambda u: not same_place(u, target), timeout=steady * 1000)
            except Exception:  # noqa: BLE001 - it stayed: the usual case
                pass
            else:  # moved on late: the asked page once more
                page.goto(target, wait_until="domcontentloaded")
                settle(page)
                self.close_overlays(page)
                loaded(page)
        return page

    def page_at(self, path: str, tag: str):
        """The gateway's page *path* for press --page and fill (#442, item 4): opened first, and
        refused when the gateway shows another page there, before anything is pressed or typed."""
        page = self.dashboard(gateway_path(path), steady=3)
        if not same_place(page.url, self.gw.base + path):
            self.save(page, f"{tag}-elsewhere")
            raise Fail(f"asked for {path}, the gateway shows {redact(urlsplit(page.url).path)}; nothing was {'pressed' if tag == 'press' else 'filled'}")
        return page

    @staticmethod
    def close_overlays(page) -> None:
        for sel in P.OVERLAYS * 2:  # closing one can show the next
            try:
                loc = page.locator(sel).first
                if loc.is_visible(timeout=1500):
                    loc.click()
                    page.wait_for_timeout(500)
            except Exception:  # noqa: BLE001 - an overlay that is not there is the usual case
                pass

    def save(self, page, tag: str, shot: bool = True) -> Path | None:
        """The page's text, and its screenshot unless *shot* is false: the screenshot's path."""
        n = len(list(self.pages.glob("*.txt"))) + 1
        stem = self.pages / f"{n:03d}-{tag}"
        try:
            page.locator("body").wait_for(state="attached", timeout=5000)
            text = text_of(page.locator("body"))
        except Exception:  # noqa: BLE001 - a page that went away has no text
            text = ""
        write_private(stem.with_suffix(".txt"), f"{redact(page.url)}\n\n{text}")
        if self.video and self.shows_secret(page.url, text):
            self.video.refuse("a page showed a one-time link or a key")
        if shot:
            page.screenshot(path=str(stem.with_suffix(".png")), full_page=True)
            os.chmod(stem.with_suffix(".png"), 0o600)
            return stem.with_suffix(".png")
        return None


#: The text of an element as a person reads it, with each code block's own text (#303, item 5).
#: The chat draws a code block as `.code-block`: a header with the language ("code" when it has
#: none) and the code inside the shadow root of the diffs viewer (`diffs-container`), one
#: `[data-line]` per line, which `inner_text` does not enter: it gave the word "code" alone. Each
#: block is put back as a fenced block of its lines; the rest is the element's `innerText`.
TEXT_JS = """(root) => {
  const code = (blk) => {
    for (const el of blk.querySelectorAll('*')) {
      if (!el.shadowRoot) continue
      const lines = [...el.shadowRoot.querySelectorAll('[data-line]')].map((l) => l.textContent)
      if (lines.length) return lines.join('\\n')
      if (el.shadowRoot.textContent.trim()) return el.shadowRoot.textContent
    }
    const pre = blk.querySelector('pre')
    return pre ? pre.textContent : ''
  }
  const blocks = [...root.querySelectorAll('.code-block')]
  if (!blocks.length) return root.innerText
  const clone = root.cloneNode(true)
  const copies = [...clone.querySelectorAll('.code-block')]
  blocks.forEach((b, i) => {
    const pre = document.createElement('pre')
    pre.textContent = '```\\n' + code(b).replace(/\\n$/, '') + '\\n```'
    copies[i].replaceWith(pre)
  })
  const box = document.createElement('div')
  Object.assign(box.style, {position: 'absolute', left: '-100000px', top: '0', width: (root.offsetWidth || 800) + 'px'})
  box.setAttribute('aria-hidden', 'true')
  box.appendChild(clone)
  document.body.appendChild(box)
  try { return clone.innerText } finally { box.remove() }
}"""


def text_of(loc) -> str:
    """*loc*'s text with its code blocks (TEXT_JS)."""
    return loc.evaluate(TEXT_JS)


def settle(page, secs: float = 10) -> None:
    """The page loaded and, for a while, quiet. The dashboard never goes quiet (its live
    updates), so a page that is still busy after *secs* is taken as it is."""
    page.wait_for_load_state("load", timeout=60_000)
    try:
        page.wait_for_load_state("networkidle", timeout=secs * 1000)
    except Exception:  # noqa: BLE001 - a page with a live connection
        pass


def same_place(now: str, want: str) -> bool:
    """The page is at *want*: the same path, and the same `#` part when *want* has one (the
    dashboard's own pages keep their place after `#`). A redirect that adds a query is the same."""
    a, b = urlsplit(now), urlsplit(want)
    ap, bp = a.path.rstrip("/"), b.path.rstrip("/")
    # `#/` is the app's first page, as no `#` part is (#458: `--page "/apps/issue-radar-ee#/"`
    # landed on `/apps/issue-radar-ee` and was refused).
    af, bf = (f if f != "/" else "" for f in (a.fragment, b.fragment))
    # `/chat` sends the browser on to a new chat of its own (`/chat/<id>`): still the asked place.
    return (ap == bp or bool(bp) and ap.startswith(bp + "/")) and (not b.fragment or af == bf)


def loaded(page, secs: float = 60) -> None:
    """Wait until the page no longer shows an app's loading frame ("Loading Issue Radar EE..."),
    at most *secs* (and never longer than TRIAL_WAIT_SECS)."""
    secs = min(secs, wait_secs())
    frame = page.get_by_text(re.compile(P.LOADING))
    end = time.monotonic() + secs
    while time.monotonic() < end:
        try:
            if not any(x.is_visible() for x in frame.all()):
                return
        except Exception:  # noqa: BLE001 - the page changed while it was read
            pass
        page.wait_for_timeout(500)
    raise Fail(f"the page still shows its loading frame after {int(secs)} s")


def redact(url: str) -> str:
    return re.sub(r"(token|code|state)=[^&#\s]+", r"\1=<x>", url)


# ---------------------------------------------------------------- the chat

def last_answer(page) -> str:
    n = page.locator(P.ASSISTANT).count()
    if not n:
        return ""
    msg = page.locator(P.ASSISTANT).nth(n - 1)
    bubble = msg.locator(P.BUBBLE)
    return text_of(bubble.last if bubble.count() else msg).strip()


def answer_texts(page) -> list[str]:
    """The text of each assistant message the page holds now, in order."""
    out = []
    for i in range(page.locator(P.ASSISTANT).count()):
        msg = page.locator(P.ASSISTANT).nth(i)
        bubble = msg.locator(P.BUBBLE)
        out.append(text_of(bubble.last if bubble.count() else msg).strip())
    return out


def answers_since(page, before: list[str]) -> list[str]:
    """The text of each assistant message after the ones *before* held (a say's answer, and the
    plan the gateway writes into the chat after a proposal), in order. The chat keeps only a
    window of messages in the page (#464), so the old ones are found by the last of them, not
    by their number: with it scrolled out of the page, every message after the last old text
    still in the page is new, and with none of them left, only the last message is known new."""
    now = answer_texts(page)
    start = len(before) if now[:len(before)] == before else None
    if start is None and before:
        old = [i for i, t in enumerate(now) if t in before]
        start = old[-1] + 1 if old else (len(now) - 1 if now else 0)
    return [t for t in now[start or 0:] if t]


def new_answer(page, before: list[str]) -> bool:
    """Whether the page holds an assistant message the say got (#464): one more than before, or a
    last one whose text differs from the last before. Counting alone missed the answer when a
    long one pushed older messages out of the page."""
    now = answer_texts(page)
    return len(now) > len(before) or bool(now) and (not before or now[-1] != before[-1])


def busy(page) -> bool:
    return any(loc.is_visible() for loc in page.locator(P.BUSY).all())


def chat_file(br: Browser) -> Path:
    """Where the chat of this gateway is kept: one per gateway of the run, by its port."""
    return br.dir / f"chat-{br.gw.port}"


def chat_page(br: Browser):
    """The chat this gateway talks in: the one the last say used, else a new one. `/chat` alone
    opens a new chat each time, so the address of the chat is kept in <run>/browser/chat-<port>."""
    f = chat_file(br)
    path = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    return br.dashboard(path if path.startswith(P.CHAT_PATH) else P.CHAT_PATH)


def keep_chat(br: Browser, page) -> None:
    u = urlsplit(page.url)
    if u.path.startswith(P.CHAT_PATH + "/"):
        write_private(chat_file(br), u.path + (f"?{u.query}" if u.query else ""))


#: How long press --page waits for a chat the press opens (#450, item 2): the dashboard moves to
#: the new chat after it made the session, which is after the page went quiet.
CHAT_OPEN_SECS = 10.0


def opened_chat(br: Browser, page, before: list, secs: float = CHAT_OPEN_SECS):
    """The page of a chat the press opened, in this tab or a new one, or None after *secs*."""
    end = time.monotonic() + secs
    while True:
        for p in [page, *[x for x in br.ctx.pages if x not in before]]:
            if urlsplit(p.url).path.startswith(P.CHAT_PATH + "/"):
                return p
        if time.monotonic() > end:
            return None
        page.wait_for_timeout(250)


def note_said(run: Path, text: str) -> None:
    """One line of ``<run>/said.jsonl``: what the person typed in the chat, which it#b3 reads
    their written acceptance from (#458)."""
    run.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": text}, ensure_ascii=False)
    with open(run / "said.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def scrub(text: str) -> str:
    """*text* without a one-time link's value or anything shaped like a key (it#k1's patterns)."""
    text = ONE_TIME.sub(lambda m: m.group(0).split("=", 1)[0] + "=<x>", text)
    for shape in KEY_SHAPES:
        text = shape.sub("<x>", text)
    return text


def note_answer(run: Path, text: str) -> None:
    """One line of ``<run>/answered.jsonl``: the agent's finished answer to a say, scrubbed, which
    it#b7 reads for a block handed to the person before the door's refusal (#462)."""
    run.mkdir(parents=True, exist_ok=True)
    line = json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": scrub(text)},
                      ensure_ascii=False)
    with open(run / "answered.jsonl", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def say(br: Browser, text: str, quiet: float = 4.0) -> int:
    page = chat_page(br)
    page.locator(P.COMPOSER).first.wait_for(state="visible", timeout=60_000)
    before = answer_texts(page)
    page.locator(P.COMPOSER).first.click()
    page.keyboard.insert_text(text)
    page.keyboard.press("Enter")
    note_said(br.run, text)
    end = time.monotonic() + wait_secs()
    seen, since = None, time.monotonic()
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        if busy(page) or not new_answer(page, before):
            seen, since = None, time.monotonic()
            continue
        now = last_answer(page)
        if not now or now != seen:
            seen, since = now, time.monotonic()
        elif time.monotonic() - since >= quiet:
            keep_chat(br, page)
            for answer in answers_since(page, before):
                note_answer(br.run, answer)
            br.save(page, "say")
            print(f"answered ({len(now)} characters)")
            return 0
    br.save(page, "say-timeout")
    raise Fail(f"no finished answer within {int(wait_secs())} s")


def read(br: Browser) -> int:
    page = chat_page(br)
    try:
        page.locator(P.ASSISTANT).first.wait_for(state="visible", timeout=60_000)
    except Exception:  # noqa: BLE001
        raise Fail("the chat has no answer of the agent") from None
    br.save(page, "read")
    print(last_answer(page))
    return 0


# ---------------------------------------------------------------- pages the agent opened

def open_next(br: Browser) -> int:
    opened = br.run / "opened"
    lines = [x.strip() for x in opened.read_text(encoding="utf-8").splitlines() if x.strip()] if opened.exists() else []
    pos_f = br.dir / "opened-next"
    pos = int(pos_f.read_text().strip() or 0) if pos_f.exists() else 0
    if pos >= len(lines):
        raise Fail("the agent opened no address since the last open-next")
    url = lines[pos]
    if not re.match(r"^https?://", url):
        raise Fail(f"line {pos + 1} of opened is not a web address")
    if br.video and ONE_TIME.search(url):
        br.video.refuse("open-next of a sign-in link")
    page = br.dashboard() if br.gw else br.ctx.new_page()
    page.goto(url, wait_until="domcontentloaded")
    settle(page)
    br.close_overlays(page)
    br.save(page, "open")
    write_private(pos_f, str(pos + 1))
    # A one-use address (a sign-in link) is not kept: type-key cannot open it again.
    write_private(br.dir / "current", "" if re.search(r"(token|code|state)=", url) else url)
    print(f"opened {redact(url)}")
    return 0


def field(page, name: str):
    if name.startswith("css=") or re.search(r"[#\[\].=]", name):
        return page.locator(name.removeprefix("css=")).first
    for loc in (page.get_by_label(name), page.get_by_placeholder(name)):
        if loc.count():
            return loc.first
    raise Fail(f"no field {name!r} on the page")


def origin(url: str) -> str:
    """scheme://host[:port] of an address, the port only when it is not the scheme's own."""
    u = urlsplit(url)
    port = u.port if u.port not in (None, {"http": 80, "https": 443}.get(u.scheme)) else None
    return f"{u.scheme}://{(u.hostname or '').lower()}" + (f":{port}" if port else "")


def on_origin(page, want: str, what: str) -> None:
    """Refuse to fill a key unless the page is on *want*: the address comes from the agent under
    test, and a page of anyone else's could read the key as it is filled."""
    if origin(page.url) != want:
        raise Fail(f"{what} is typed only on {want}; this page is on {origin(page.url)}")


def type_key(br: Browser, name: str, which: str, submit: str = "") -> int:
    if not br.gw:
        raise Fail("type-key needs the gateway: a key is typed only on its own pages")
    want = origin(br.gw.base)
    cur = br.dir / "current"
    url = cur.read_text(encoding="utf-8").strip() if cur.exists() else ""
    if not url:
        raise Fail("no page to type into: run open-next first (a one-use address cannot be opened again)")
    if origin(url) != want:
        raise Fail(f"a key is typed only on the gateway's own pages ({want}), not on {origin(url)}")
    value = secret(which)
    page = br.dashboard()
    if page.url != url:
        page.goto(url, wait_until="domcontentloaded")
        settle(page)
    br.close_overlays(page)
    box = field(page, name)
    on_origin(page, want, which)  # after every redirect, right before the key goes in
    action = box.evaluate("e => (e.form && e.form.action) || ''")
    if action and origin(action) != want:
        raise Fail(f"the field's form sends to {origin(action)}, not to the gateway")
    br.filled = True
    box.fill(value)
    masked = (box.get_attribute("type") or "") == "password"
    if submit:
        page.get_by_role("button", name=submit).first.click()
        settle(page)
    still = False
    try:
        still = box.input_value(timeout=2000) == value
    except Exception:  # noqa: BLE001 - the field went away with the submit
        pass
    br.save(page, "type-key", shot=masked or not still)
    print(f"typed {which} into {name}" + (f", pressed {submit}" if submit else ""))
    return 0


# ---------------------------------------------------------------- a button, a dialog (#276, item 2)

def gateway_path(path: str) -> str:
    """A page of the gateway named by its path (and query, `#` part): never another origin."""
    if not path.startswith("/") or path.startswith("//") or re.search(r"[\s\\]", path):
        raise Fail(f"--page is a path on the gateway, /<path>[?query][#place], not {path!r}")
    return path


def named(page, text: str):
    """The visible buttons and links whose whole name is *text*, newest (last) first."""
    found = []
    for role in P.PRESS_ROLES:
        for loc in page.get_by_role(role, name=text, exact=True).all():
            try:
                if loc.is_visible():
                    found.append(loc)
            except Exception:  # noqa: BLE001 - gone while it was read
                pass
    return found[::-1]


def wait_named(page, text: str, secs: float = 60):
    end = time.monotonic() + secs
    while True:
        found = named(page, text)
        if found:
            return found[0]
        if time.monotonic() > end:
            return None
        page.wait_for_timeout(500)


def press(br: Browser, text: str, path: str = "") -> int:
    """Press the button or link named *text* on the chat of this gateway (an approval card in the
    agent's answer) or on the gateway's page *path*. A press that opens a chat makes it the chat
    of this gateway."""
    page = br.page_at(path, "press") if path else chat_page(br)
    target = wait_named(page, text)
    if target is None:
        br.save(page, "press-none")
        raise Fail(f"no button or link named {text!r} on {redact(urlsplit(page.url).path)}")
    if not target.is_enabled():
        br.save(page, "press-disabled")
        raise Fail(f"{text!r} cannot be pressed now (disabled)")
    before = list(br.ctx.pages)
    target.click()
    settle(page, 5)
    if path:
        # #450, item 2: a press on a page that opens a chat ("New product on the factory") gets
        # there after the page went quiet, or in a new tab; that chat becomes this gateway's.
        page = opened_chat(br, page, before) or page
    br.close_overlays(page)
    keep_chat(br, page)
    br.save(page, "press")
    print(f"pressed {text}" + ("" if origin(page.url) == origin(br.gw.base) else f"; the page is on {origin(page.url)}"))
    return 0


def press_until_idle(br: Browser, text: str, quiet: float = 6.0) -> int:
    """Press each card named *text* in the chat once, as the agent's turn shows it, in one
    browser for the whole turn (#303, item 6: one browser start per card took about 20 s, slower
    than the agent). Done when the turn is over: no card left to press and nothing busy for
    *quiet* seconds; at most TRIAL_WAIT_SECS."""
    page = chat_page(br)
    page.locator(P.COMPOSER).first.wait_for(state="visible", timeout=60_000)
    pressed, since = 0, time.monotonic()
    end = time.monotonic() + wait_secs()
    while time.monotonic() < end:
        todo = [x for x in named(page, text)
                if not x.evaluate("e => e.dataset.trialPressed === '1'") and x.is_enabled()]
        if todo:
            for x in reversed(todo):   # oldest first, as the agent asked them
                x.evaluate("e => { e.dataset.trialPressed = '1' }")
                x.click()
                pressed += 1
                print(f"pressed {text} ({pressed})", flush=True)
            since = time.monotonic()
        elif busy(page):
            since = time.monotonic()
        elif time.monotonic() - since >= quiet:
            keep_chat(br, page)
            br.save(page, "press-until-idle")
            print(f"the turn is over: pressed {text} {pressed} time(s)")
            return 0
        page.wait_for_timeout(500)
    br.save(page, "press-until-idle-timeout")
    raise Fail(f"the turn was not over within {int(wait_secs())} s (pressed {text} {pressed} time(s))")


def pairs(values: list[str], what: str) -> list[tuple[str, str]]:
    out = []
    for v in values:
        name, eq, val = v.partition("=")
        if not eq or not name.strip():
            raise Fail(f"{what} takes <field>=<value>, not {name!r}")
        out.append((name.strip(), val))
    return out


def find_dialog(br: Browser, page, dialog_name: str, opener: str):
    """The visible dialog named *dialog_name* on *page* (opened with *opener* first), or None."""
    # By its name, or by the heading it shows (#303, item 4): the crew editor's name is "Create a
    # new Crew" (its aria-label), while the heading a person reads is "New Crew".
    dlg = page.get_by_role("dialog", name=dialog_name, exact=True).or_(
        page.get_by_role("dialog").filter(has=page.get_by_role("heading", name=dialog_name, exact=True)))
    if not dlg.count() and opener:
        button = wait_named(page, opener, 30)
        if button is None:
            br.save(page, "fill-no-opener")
            raise Fail(f"no button or link named {opener!r} to open {dialog_name!r}")
        button.click()
        settle(page, 3)
    try:
        dlg.first.wait_for(state="visible", timeout=30_000)
    except Exception:  # noqa: BLE001
        return None
    return dlg.first


def fill_dialog(br: Browser, dialog_name: str, path: str, opener: str):
    """#454 item 6: the page fill was asked for, with its dialog. When the page it landed on is
    another one, or the dialog is not there, the page is opened once more before fill refuses."""
    for attempt in (1, 2):
        page = br.dashboard(gateway_path(path), steady=3) if path else br.dashboard("/")
        here = not path or same_place(page.url, br.gw.base + path)
        dlg = find_dialog(br, page, dialog_name, opener) if here else None
        here = here and (not path or same_place(page.url, br.gw.base + path))
        if dlg is not None and here:
            return page, dlg
        if attempt == 2:
            if not here:
                br.save(page, "fill-elsewhere")
                raise Fail(f"asked for {path}, the gateway shows {redact(urlsplit(page.url).path)}; nothing was filled")
            br.save(page, "fill-none")
            raise Fail(f"no dialog {dialog_name!r} on the page" + (f" after pressing {opener!r}" if opener else ""))
        print(f"{dialog_name!r}: " + ("the page moved to " + redact(urlsplit(page.url).path) if not here
                                       else "no such dialog") + "; opening the page once more", flush=True)
        page.close()
    raise AssertionError("unreachable")


def fill(br: Browser, dialog_name: str, sets: list[str], keys: list[str], submit: str = "", path: str = "",
         opener: str = "") -> int:
    """Fill the dialog named *dialog_name* on the gateway's page *path*: --set types text, --key
    one of the person's keys (as type-key: only on the gateway's origin, its form sending there,
    never printed, no screenshot while a visible field holds it); then press *submit* in it."""
    texts, keyed = pairs(sets, "--set"), pairs(keys, "--key")
    for _f, name in keyed:
        if name not in SECRETS:
            raise Fail(f"no key named {name!r}: one of {', '.join(SECRETS)}")
    want = origin(br.gw.base)
    page, dlg = fill_dialog(br, dialog_name, path, opener)
    for name, val in texts:
        field(dlg, name).fill(val)
    masked = True
    for name, which in keyed:
        box = field(dlg, name)
        on_origin(page, want, which)   # right before the key goes in
        action = box.evaluate("e => (e.form && e.form.action) || ''")
        if action and origin(action) != want:
            raise Fail(f"the field's form sends to {origin(action)}, not to the gateway")
        br.filled = True
        box.fill(secret(which))
        masked = masked and (box.get_attribute("type") or "") == "password"
    if submit:
        button = dlg.get_by_role("button", name=submit, exact=True)
        end = time.monotonic() + 60
        while not (button.count() and button.first.is_enabled()):
            if time.monotonic() > end:
                br.save(page, "fill-disabled", shot=masked)
                raise Fail(f"{submit!r} in {dialog_name!r} cannot be pressed")
            page.wait_for_timeout(500)
        button.first.click()
        settle(page, 5)
    br.save(page, "fill", shot=masked)
    done = [n for n, _v in texts] + [f"{n} ({w})" for n, w in keyed]
    print(f"filled {', '.join(done) or 'nothing'} in {dialog_name}" + (f", pressed {submit}" if submit else ""))
    return 0


# ---------------------------------------------------------------- the accounts link

def accounts(br: Browser, repo: str, host: str):
    path = P.ACCOUNTS_PATH.format(repo=quote(repo, safe="/")) + (f"&host={quote(host)}" if host else "")
    return br.dashboard(path)


def connected(page, base: str, repo: str) -> bool:
    try:
        _binding(page, base, repo)
        return True
    except Fail as e:
        if "is connected on this gateway" in str(e):
            return False
        raise


def connect(br: Browser, repo: str, host: str) -> None:
    """Connect *repo* on the gateway as the person: "Connect a repository" with its address and
    the person's operator key, then wait until the gateway lists it (#276, item 6)."""
    forge = f"https://{host}" if host else os.environ.get("GITLAB_URL", "").rstrip("/")
    if not re.match(r"^https?://[^/\s]+$", forge):
        raise Fail(f"{repo} is not connected, and neither --host nor GITLAB_URL says which GitLab it is on")
    page = br.dashboard(P.CONNECT_PATH)
    dlg = page.get_by_role("dialog", name=P.CONNECT_DIALOG, exact=True)
    choice = page.locator(P.CONNECT_CHOICE)
    end = time.monotonic() + 30
    while not dlg.count():
        # #454 item 3: a factory gateway shows "Start the factory" there; the dialog opens from
        # its "Connect a repository" link, as the person opens it.
        if choice.count() and choice.first.is_visible():
            choice.first.click()
            print(f"pressed {P.CONNECT_DIALOG!r} under \"Start the factory\"")
            break
        if time.monotonic() > end:
            break
        page.wait_for_timeout(500)
    try:
        dlg.first.wait_for(state="visible", timeout=30_000)
    except Exception:  # noqa: BLE001
        br.save(page, "connect-none")
        raise Fail(f"{repo} is not connected, and the gateway shows no {P.CONNECT_DIALOG!r}") from None
    dlg = dlg.first
    dlg.locator(P.CONNECT_URL).fill(f"{forge}/{repo}")
    on_origin(page, origin(br.gw.base), "operator")
    br.filled = True
    dlg.locator(P.CONNECT_TOKEN).fill(secret("operator"))
    button = dlg.get_by_role("button", name=P.CONNECT_SUBMIT, exact=True)
    allow = dlg.get_by_role("button", name=P.CONNECT_ALLOW, exact=True)
    allowed = False
    end = time.monotonic() + 60
    while not (button.count() and button.first.is_enabled()):
        # A GitLab the gateway does not allow yet: the dialog offers "Allow this address", which
        # the person presses once (#303, item 3); Connect is pressable after it.
        if not allowed and allow.count() and allow.first.is_visible() and allow.first.is_enabled():
            allow.first.click()
            allowed = True
            print(f"pressed {P.CONNECT_ALLOW!r} for {forge}")
        if time.monotonic() > end:
            br.save(page, "connect-disabled", shot=False)
            raise Fail(f"{P.CONNECT_SUBMIT!r} cannot be pressed for {repo} (the dialog says why)")
        page.wait_for_timeout(500)
    button.first.click()
    end = time.monotonic() + min(wait_secs(), 180)
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        if connected(page, br.gw.base, repo):
            br.save(page, "connect", shot=False)
            print(f"connected {repo}")
            page.close()
            return
    br.save(page, "connect-timeout", shot=False)
    raise Fail(f"{repo} was not connected in time (the dialog says why)")


def gl_accounts(br: Browser, repo: str, host: str = "") -> int:
    probe = br.dashboard()
    was = connected(probe, br.gw.base, repo)
    probe.close()
    if not was:
        connect(br, repo, host)
    page = accounts(br, repo, host)
    try:
        page.locator(f"{P.GL_CREATE}, {P.GL_ROW}").first.wait_for(state="visible", timeout=120_000)
    except Exception:  # noqa: BLE001
        br.save(page, "gl-accounts-none")
        raise Fail(f"the accounts link of {repo} shows neither the button nor the accounts") from None
    if page.locator(P.GL_CREATE).count():
        page.locator(P.GL_CREATE).first.click()
    end = time.monotonic() + min(wait_secs(), 600)
    last: dict[str, str] = {}
    gone = 0
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        if page.locator(P.GL_FAILED).count() and page.locator(P.GL_FAILED).first.is_visible():
            br.save(page, "gl-accounts-failed")
            raise Fail("the gateway did not create every account (the page says why)")
        try:
            rows = {(r.get_attribute("data-testid") or "").removeprefix("ee-create-row-"): r.get_attribute("data-state")
                    for r in page.locator(P.GL_ROW).all()}
        except Exception:  # noqa: BLE001 - the block redrew while it was read
            continue
        if rows:
            last = rows
        if page.locator(P.GL_CREATE).count() or not last:
            gone = 0
            continue
        # Done as soon as no account is left to make: every row done, or the rows gone for a few
        # seconds with no button and no failure (RepoSetupBlock.tsx: once every account exists the
        # accounts line is drawn done, without the rows; the run's last rows may not have been read).
        gone = 0 if rows else gone + 1
        if (rows and all(v == "done" for v in rows.values())) or gone >= 3:
            br.save(page, "gl-accounts")
            for k in sorted(last):
                print(f"{k}: done")
            return 0
    br.save(page, "gl-accounts-timeout")
    raise Fail("the accounts were not all made in time")


# ---------------------------------------------------------------- the repository's Setup page

def repo_ref(repo: str, host: str) -> str:
    """`<provider>:<host>:<path>`, the repository as the app's address names it."""
    host = host or urlsplit(os.environ.get("GITLAB_URL", "")).hostname or ""
    if not host:
        raise Fail("--host or GITLAB_URL names the repository's host")
    return f"{'github' if host == 'github.com' else 'gitlab'}:{host}:{repo}"


def setup_page(br: Browser, repo: str, host: str):
    return br.dashboard(P.SETUP_REPO_PATH.format(repo=quote(repo_ref(repo, host), safe=":/")))


def approvers(br: Browser, repo: str, host: str, logins: list[str]) -> int:
    """#454 item 4: "Who approves merges", an inline field of the Setup page: the logins, Save,
    and done once the field closes (the line is done) with no refusal."""
    if not logins or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", x) for x in logins):
        raise Fail("approvers takes one or more logins (letters, digits, _ . -)")
    page = setup_page(br, repo, host)
    field_, change = page.locator(P.APPROVERS_FIELD), page.locator(P.APPROVERS_CHANGE)
    end = time.monotonic() + 60
    while not (field_.count() and field_.first.is_visible()):
        if change.count() and change.first.is_visible():
            change.first.click()   # named already: "Change" opens the field again
        if time.monotonic() > end:
            br.save(page, "approvers-none")
            raise Fail(f"the Setup page of {repo} shows no field for who approves merges")
        page.wait_for_timeout(500)
    field_.first.fill(", ".join(logins))
    page.locator(P.APPROVERS_SAVE).first.click()
    end = time.monotonic() + 60
    while time.monotonic() < end:
        page.wait_for_timeout(500)
        bad = page.locator(P.APPROVERS_INVALID)
        if bad.count() and bad.first.is_visible():
            br.save(page, "approvers-refused")
            raise Fail(f"the page refused the approvers: {text_of(bad.first)[:200]}")
        if not field_.count() or not field_.first.is_visible():
            br.save(page, "approvers")
            print(f"approvers of {repo}: {', '.join(logins)}")
            return 0
    br.save(page, "approvers-timeout")
    raise Fail("the approvers were not saved in time (the page says why)")


def crews_line(page) -> tuple[str, str]:
    """The Crews line's state (`data-state`, "" when it is not drawn) and its text."""
    line = page.locator(P.CREWS_LINE)
    try:
        if line.count():
            return line.first.get_attribute("data-state") or "", text_of(line.first)
    except Exception:  # noqa: BLE001 - the block redrew while it was read
        pass
    return "", ""


def create_failed(br: Browser, page, tag: str, what: str) -> None:
    """The crew create run's failure box (`CreateFailure`, `CannotCreate`) on the Crews line. The
    accounts line draws the same boxes for its own run: those are not the crews' (#509)."""
    bad = page.locator(P.CREWS_LINE).locator(P.GL_FAILED)
    try:
        said = text_of(bad.first)[:200] if bad.count() and bad.first.is_visible() else None
    except Exception:  # noqa: BLE001 - the line redrew while it was read
        said = None
    if said is not None:
        br.save(page, tag)
        raise Fail(f"the gateway did not create {what}: {said}")


def add_crew(br: Browser, repo: str, host: str, name: str) -> int:
    """#454 item 5: "Add a crew" on the Setup page, the crew editor's Name, "Create Crew".
    #491: once the Crews line is done the button is behind that line's "Change"
    (`RepoSetupBlock.tsx`), which is pressed first. #509: a Crews line left open by a crew
    without an account (after go-live, a crew added before it) draws neither: on GitLab its
    "Create its account" goes first, and the line is done again. On GitLab the command is done
    once the new crew has its account too: the page makes it when the editor closes, so the
    command waits for the Crews line to be done (it#b1, it#b6), not only for the editor."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,40}", name):
        raise Fail(f"{name!r} is no crew name")
    gitlab = repo_ref(repo, host).startswith("gitlab:")
    page = setup_page(br, repo, host)
    model = scoped_crew(crews_of(page, br.gw.base, repo, host), name)
    button, change = page.locator(P.ADD_CREW), page.locator(P.CREWS_CHANGE)
    create = page.locator(P.CREW_ACCOUNTS_CREATE)
    created = False
    end = time.monotonic() + min(wait_secs(), 60)
    while not (button.count() and button.first.is_visible()):
        try:   # the line can redraw between the read and the press
            if not created and create.count() and create.first.is_visible() and create.first.is_enabled():
                create.first.click(timeout=5000)
                created = True
                print("pressed the Crews line's create button for the crews without an account")
                end = time.monotonic() + min(wait_secs(), 600)   # the accounts are made on the code host
            elif change.count() and change.first.is_visible() and change.first.get_attribute("aria-expanded") != "true":
                change.first.click(timeout=5000)
        except Exception:  # noqa: BLE001
            pass
        if created:   # before the press, a refused plan's box belongs to the line's own reason
            create_failed(br, page, "add-crew-accounts-failed", "the accounts of the crews without one")
        if time.monotonic() > end:
            br.save(page, "add-crew-none")
            state, text = crews_line(page)
            if state in ("todo", "wait", "bad"):
                raise Fail(f"the Setup page of {repo} shows no \"Add a crew\": its Crews line is open ({state}), "
                           f"a crew has no account and the line has no button that creates it: {text[:200]}")
            raise Fail(f"the Setup page of {repo} shows no \"Add a crew\", and no \"Change\" on its Crews line")
        page.wait_for_timeout(500)
    button.first.click()
    dlg = find_dialog(br, page, P.CREW_DIALOG, "") or find_dialog(br, page, P.CREW_HEADING, "")
    if dlg is None:
        br.save(page, "add-crew-no-editor")
        raise Fail("\"Add a crew\" opened no crew editor")
    field(dlg, P.CREW_NAME).fill(name)
    create = dlg.get_by_role("button", name=P.CREW_CREATE, exact=True)
    end = time.monotonic() + 60
    while not (create.count() and create.first.is_enabled()):
        if time.monotonic() > end:
            br.save(page, "add-crew-disabled")
            raise Fail(f"{P.CREW_CREATE!r} cannot be pressed (the editor says why)")
        page.wait_for_timeout(500)
    create.first.click()
    try:
        dlg.wait_for(state="hidden", timeout=60_000)
    except Exception:  # noqa: BLE001
        br.save(page, "add-crew-open")
        raise Fail(f"the crew editor did not close after {P.CREW_CREATE!r} (it says why)") from None
    print(f"added crew {name} to {repo}")
    if model is not None:
        same_settings(page, br.gw.base, repo, host, name, model)
    if gitlab:
        crew_account(br, page, repo, name)
    br.save(page, "add-crew")
    return 0


def crews_of(page, base: str, repo: str, host: str) -> list[dict]:
    """The repository's crews as the Crews page reads them (`GET /crews`)."""
    return _api(page, base, f"/crews?{urlencode(crew_ref(repo, host))}").get("crews") or []


def crew_ref(repo: str, host: str) -> dict:
    """The repository as the crew routes name it: owner, repo, provider, host (`bindingRepoRef`)."""
    provider, h, path = repo_ref(repo, host).split(":", 2)
    owner, _, name = path.rpartition("/")
    return {"owner": owner, "repo": name, "provider": provider, "host": h}


def scoped_crew(crews: list[dict], name: str) -> dict | None:
    """#523: the first work crew with a scope, the one go-live set up. None before go-live: the
    crews are still as the editor made them, and go-live gives them their scope and prompt."""
    for c in sorted(crews, key=lambda c: str(c.get("created_at") or "")):
        triage = str(c.get("extra_prompt") or "").startswith(TRIAGE_RECORD)
        if c.get("name") != name and c.get("labels") and not triage:
            return c
    return None


#: How a triage crew's record begins (`ee_triage.RECORD_PROMPT`): its scope is the triager's.
TRIAGE_RECORD = "This is a triage crew:"


def same_settings(page, base: str, repo: str, host: str, name: str, model: dict) -> None:
    """#523 (!552: Vega): the product adds a crew with no scope and no prompt (`CrewEditor`
    DEFAULTS) and has no way to copy them, and go-live set them only on the crews it found. The
    kit does what the person did there: the new crew gets the first crew's scope and factory
    prompt, saved through the crew update the editor's Save and go-live's apply use (`PUT /crew`)."""
    new = next((c for c in crews_of(page, base, repo, host) if c.get("name") == name), None)
    if new is None:
        raise Fail(f"crew {name} is not among the crews of {repo} after the editor closed")
    if new.get("labels") or new.get("extra_prompt"):
        return
    body = {**crew_ref(repo, host), "id": new.get("id"), "labels": model.get("labels"),
            "extra_prompt": model.get("extra_prompt") or ""}
    r = page.request.put(f"{base}/api/apps/issue-radar-ee/crew", data=json.dumps(body),
                         headers={"Origin": base, "Content-Type": "application/json"})
    if r.status != 200:
        raise Fail(f"crew {name} kept no scope: PUT /crew answered HTTP {r.status}: {r.text()[:200]}")
    saved = (r.json() or {}).get("crew") or {}
    if not saved.get("labels"):
        raise Fail(f"crew {name} kept no scope: the gateway saved none")
    print(f"crew {name}: the scope and factory prompt of crew {model.get('name')}, "
          "as the person gave them in !552 (the product adds a crew with neither)")


def crew_account(br: Browser, page, repo: str, name: str) -> None:
    """#509: wait until the crew just added has its GitLab account. The page starts making it
    when the editor closes (`closeCrewEditor`); a command that closed the browser then left the
    crew without one (!531: Altair). Done when the Crews line is done again, after it was seen
    open for the new crew, or after it stayed done for a while (the account was quick). A line
    that offers "Create its account" instead (the run did not start) gets it pressed once."""
    create = page.locator(P.CREW_ACCOUNTS_CREATE)
    pressed, seen_open, done_for, idle = False, False, 0, 0
    start = time.monotonic()
    end = start + min(wait_secs(), 600)
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        create_failed(br, page, "add-crew-account-failed", f"the account of crew {name}")
        state, _ = crews_line(page)
        if state == "done":
            done_for += 1
            # A line still drawn done from before the add is not the new crew's account: done
            # counts once the line was seen open for the new crew, or after it stayed done 30 s.
            if seen_open or done_for >= 30:
                print(f"crew {name}: its account is made")
                return
            continue
        done_for = 0
        if not state:
            continue
        seen_open = True
        try:
            # While the run makes it, the button stays, disabled, as "Creating…" (`createButton`).
            shown = create.count() and create.first.is_visible()
            if not pressed and shown and create.first.is_enabled():
                create.first.click(timeout=5000)
                pressed = True
                print(f"pressed the Crews line's create button for crew {name}")
        except Exception:  # noqa: BLE001 - the line redrew between the read and the press
            shown = True
        # Open with no create button: the page makes no account here (no plan, or only the
        # paste field); waiting longer changes nothing.
        idle = 0 if shown else idle + 1
        if idle >= 20:
            break
    br.save(page, "add-crew-no-account")
    state, text = crews_line(page)
    raise Fail(f"crew {name} has no account of its own: the Crews line is {state or 'not drawn'}: {text[:200]}")


# ---------------------------------------------------------------- "Use the factory's merger"

def use_factory(br: Browser, repo: str, host: str) -> int:
    """Item 3 of operation 3's move: the person presses "Use the factory's merger" on the
    repository's Setup page, reads the plan (printed) and presses "Change it"."""
    provider = "github" if host == "github.com" else "gitlab"
    page = br.dashboard(P.MERGER_PATH.format(repo=quote(f"{provider}:{host}:{repo}", safe=":/")))
    apply = page.locator(P.MERGER_APPLY)
    # Opened at the preview's address the page reads the plan by itself, its button disabled
    # ("Reading…") meanwhile: wait for the plan or an error, and press the button only once
    # it can be pressed and neither has come.
    pressed, seen = False, False
    end = time.monotonic() + 120
    while not (apply.count() or page.locator(P.MERGER_ERROR).count()):
        start = page.locator(P.MERGER_START)
        if start.count():
            seen = True
            try:   # the button can go between the count and this read: the plan came
                if not pressed and start.first.is_enabled(timeout=1000):
                    start.first.click(timeout=5000)
                    pressed = True
            except Exception:  # noqa: BLE001 - read again on the next round
                pass
        if time.monotonic() > end:
            br.save(page, "use-factory-none")
            raise Fail(f"the Setup page of {repo} shows no plan of \"Use the factory's merger\"" +
                       ("" if seen else " and no such button"))
        page.wait_for_timeout(500)
    if not apply.count():
        br.save(page, "use-factory-refused")
        raise Fail("the gateway shows no plan (the page says why)")
    br.save(page, "use-factory-plan")
    for line in page.locator(P.MERGER_PLAN).first.inner_text().splitlines():
        if line.strip():
            print(line.strip())
    apply.first.click()
    end = time.monotonic() + min(wait_secs(), 300)
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        if page.locator(P.MERGER_ERROR).count() or page.get_by_text(P.MERGER_FAILED).count():
            br.save(page, "use-factory-failed")
            raise Fail("the change did not happen in full (the page says what was done)")
        # Changed: "Change it" is gone with no error and no failed title. The page may then show
        # "Read the plan again", or read the repository again and drop the whole block.
        if not apply.count() and not page.get_by_text("Changing…").count():
            br.save(page, "use-factory")
            print("changed")
            return 0
    br.save(page, "use-factory-timeout")
    raise Fail("the change did not finish in time")


def issue_page(br: Browser, repo: str, host: str, issue: str):
    return br.dashboard(P.ISSUE_PATH.format(n=issue, repo=quote(repo_ref(repo, host), safe=":/")))


def one_line(loc) -> str:
    return " ".join(text_of(loc).split())


#: How long the design chat may take to open (#457): the gateway makes or reuses the design's
#: clone and the page sends the first message before it opens the chat (`designSession.ts`).
DESIGN_OPEN_SECS = 300.0


def design(br: Browser, repo: str, host: str, issue: str) -> int:
    """Open the design chat of issue *issue* from its page (#457); it becomes this gateway's chat."""
    page = issue_page(br, repo, host, issue)
    button = page.locator(P.DESIGN_CHAT).first
    try:
        button.wait_for(state="visible", timeout=120_000)
    except Exception:  # noqa: BLE001
        br.save(page, "design-none")
        raise Fail(f"the page of #{issue} shows no design chat button (no design card)") from None
    before = list(br.ctx.pages)
    button.click()
    end = time.monotonic() + min(wait_secs(), DESIGN_OPEN_SECS)
    while True:
        chat = opened_chat(br, page, before, secs=1)
        if chat is not None:
            break
        if page.locator(P.DESIGN_ERROR).count():
            br.save(page, "design-refused")
            raise Fail(f"the page of #{issue} did not open the chat: {one_line(page.locator(P.DESIGN_ERROR).first)}")
        if time.monotonic() > end:
            br.save(page, "design-timeout")
            raise Fail(f"the design chat of #{issue} did not open within {int(min(wait_secs(), DESIGN_OPEN_SECS))} s")
    chat.locator(P.COMPOSER).first.wait_for(state="visible", timeout=60_000)
    br.close_overlays(chat)
    # The chat this gateway talked in before (the start's) comes back with hand-over.
    kept, before_f = chat_file(br), before_design(br)
    if kept.exists() and not before_f.exists():
        write_private(before_f, kept.read_text(encoding="utf-8"))
    keep_chat(br, chat)
    br.save(chat, "design")
    print(f"opened the design chat of #{issue}")
    return 0


#: How long the chat of a "Needs you" row may take to open (#491): the page reads the issue and
#: its route and sends the first message before it opens the chat (`routeChat.ts`).
ROW_CHAT_OPEN_SECS = 120.0


def needs_you_chat(br: Browser, repo: str, host: str, issue: str) -> int:
    """#491: press "Open a chat" on the row of the "Needs you" list that names issue *issue*; the
    chat it opens becomes this gateway's, as with `press`."""
    page = br.dashboard(P.NEEDS_YOU_PATH.format(repo=quote(repo_ref(repo, host), safe=":/")))
    button = page.locator(P.NEEDS_YOU_CHAT.format(n=issue)).first
    try:
        button.wait_for(state="visible", timeout=int(min(wait_secs(), 120) * 1000))
    except Exception:  # noqa: BLE001
        br.save(page, "needs-you-chat-none")
        where = "no row" if not page.locator(P.NEEDS_YOU_LIST).count() else f"no row of #{issue}"
        raise Fail(f"the \"Needs you\" list of {repo} shows {where} with \"Open a chat\"") from None
    before = list(br.ctx.pages)
    button.click()
    error = page.locator(P.NEEDS_YOU_CHAT_ERROR.format(n=issue))
    end = time.monotonic() + min(wait_secs(), ROW_CHAT_OPEN_SECS)
    while True:
        chat = opened_chat(br, page, before, secs=1)
        if chat is not None:
            break
        if error.count():
            br.save(page, "needs-you-chat-refused")
            raise Fail(f"the row of #{issue} did not open the chat: {one_line(error.first)}")
        if time.monotonic() > end:
            br.save(page, "needs-you-chat-timeout")
            raise Fail(f"the chat of the row of #{issue} did not open within {int(min(wait_secs(), ROW_CHAT_OPEN_SECS))} s")
    chat.locator(P.COMPOSER).first.wait_for(state="visible", timeout=60_000)
    br.close_overlays(chat)
    keep_chat(br, chat)
    br.save(chat, "needs-you-chat")
    print(f"opened the chat of the \"Needs you\" row of #{issue}")
    return 0


def before_design(br: Browser) -> Path:
    """Where `design` keeps the chat this gateway talked in before it (the start's chat)."""
    return br.dir / f"chat-{br.gw.port}-before-design"


def filed(br: Browser, page, tag: str) -> int:
    br.save(page, tag)
    rows = page.locator(P.DESIGN_PART).all()
    for row in rows:
        print(one_line(row))
    print(f"filed: {len(rows)} step(s)")
    before_f = before_design(br)
    if before_f.exists():
        write_private(chat_file(br), before_f.read_text(encoding="utf-8"))
        before_f.unlink()
        print("say and read are in the chat before the design again")
    return 0


def hand_over(br: Browser, repo: str, host: str, issue: str) -> int:
    """Press "Hand over to the factory" on the page of issue *issue* and wait until its steps
    are issues (#457): the box of a handed-over design stands in place of the button."""
    page = issue_page(br, repo, host, issue)
    button = page.locator(P.DESIGN_HANDOVER)
    end = time.monotonic() + 120
    while not (button.count() and button.first.is_visible()):
        if page.locator(P.DESIGN_FILED).count():
            print("handed over before")
            return filed(br, page, "hand-over-before")
        if time.monotonic() > end:
            br.save(page, "hand-over-none")
            raise Fail(f"the page of #{issue} shows no \"Hand over to the factory\" (no design ready)")
        page.wait_for_timeout(500)
    b = button.first
    if b.get_attribute("aria-disabled") == "true":
        why = page.locator(P.DESIGN_WHY_NOT)
        br.save(page, "hand-over-disabled")
        raise Fail("\"Hand over to the factory\" cannot be pressed now: " +
                   (one_line(why.first) if why.count() else (b.get_attribute("title") or "the page says no reason")))
    b.click()
    end = time.monotonic() + min(wait_secs(), 600)
    while time.monotonic() < end:
        page.wait_for_timeout(1000)
        if page.locator(P.DESIGN_FILED).count():
            return filed(br, page, "hand-over")
        if page.locator(P.DESIGN_ERROR).count():
            br.save(page, "hand-over-refused")
            raise Fail(f"the hand-over was refused: {one_line(page.locator(P.DESIGN_ERROR).first)}")
        cut = page.locator(P.DESIGN_UNFINISHED)
        if cut.count() and not (button.count() and button.first.get_attribute("aria-busy") == "true"):
            br.save(page, "hand-over-cut")
            raise Fail(f"the hand-over stopped part of the way: {one_line(cut.first)}")
    br.save(page, "hand-over-timeout")
    raise Fail("the steps were not filed in time")


def _api(page, base: str, path: str) -> dict:
    r = page.request.get(f"{base}/api/apps/issue-radar-ee{path}", headers={"Origin": base})
    if r.status != 200:
        raise Fail(f"GET {path.split('?')[0]} answered HTTP {r.status}")
    return r.json()


def _binding(page, base: str, repo: str) -> str:
    for b in _api(page, base, "/bindings").get("bindings") or []:
        if str(b.get("project") or "").lower() == repo.lower():
            return str(b.get("id"))
    raise Fail(f"no repository {repo} is connected on this gateway")


def sign_in(br: Browser, page) -> bool:
    """github.com's sign-in, two-factor and sudo pages, whichever of them shows. The password
    and the code go only into a page on https://github.com itself."""
    asked = False
    for _ in range(4):
        page.wait_for_load_state("domcontentloaded")
        if page.locator(P.SIGNIN_LOGIN).count():
            on_origin(page, P.GITHUB, "the GitHub password")
            login, password = github_login()
            br.filled = True
            page.fill(P.SIGNIN_LOGIN, login)
            page.fill(P.SIGNIN_PASSWORD, password)
            br.save(page, "github-sign-in", shot=False)
            page.click(P.SIGNIN_SUBMIT)
        elif page.locator(P.TOTP).count():
            on_origin(page, P.GITHUB, "the GitHub code")
            br.filled = True
            page.fill(P.TOTP, totp())
            br.save(page, "github-two-factor", shot=False)
            if page.locator(P.TOTP_SUBMIT).count():
                page.click(P.TOTP_SUBMIT)
        elif page.locator(P.SUDO_PASSWORD).count():
            on_origin(page, P.GITHUB, "the GitHub password")
            br.filled = True
            page.fill(P.SUDO_PASSWORD, github_login()[1])
            br.save(page, "github-sudo", shot=False)
            page.click(P.SUDO_SUBMIT)
        else:
            return asked
        asked = True
        settle(page)
    raise Fail("github.com kept asking to sign in")


def gl_sign_in(br: Browser, page) -> bool:
    """GitLab's own sign-in form, when the code host shows it (#459): the trial person's login and
    password, typed only into a page on the stand's GitLab (GITLAB_URL). The session stays in the
    run's browser storage, so the next picture needs none. True when it signed in."""
    if not is_sign_in(page.url) or not os.environ.get("GITLAB_URL") or origin(page.url) != origin(os.environ["GITLAB_URL"]):
        return False
    if not page.locator(P.GL_SIGNIN_PASSWORD).count():
        return False
    on_origin(page, origin(os.environ["GITLAB_URL"]), "the GitLab password")
    password = person_password(br.run)
    br.filled = True
    page.fill(P.GL_SIGNIN_LOGIN, person_login())
    page.fill(P.GL_SIGNIN_PASSWORD, password)
    br.save(page, "gitlab-sign-in", shot=False)
    page.locator(P.GL_SIGNIN_SUBMIT).first.click()
    settle(page)
    if is_sign_in(page.url):
        br.save(page, "gitlab-sign-in-refused", shot=False)
        raise Fail("the stand's GitLab did not take the person's sign-in (the page says why)")
    return True


def install(br: Browser, tab, repo: str) -> None:
    sign_in(br, tab)
    tab.wait_for_url(re.compile(r"/installations/new"), timeout=60_000)
    if tab.locator(P.INSTALL_SELECTED).count():
        tab.check(P.INSTALL_SELECTED)
        name = repo.rsplit("/", 1)[-1]
        # github.com (2026-12-11, #695) hides the search box behind its "Select repositories"
        # button; the pages in fixtures/github/ show it at once.
        if not tab.locator(P.INSTALL_REPO_SEARCH).is_visible():
            tab.locator('button:has-text("Select repositories"), summary:has-text("Select repositories")').first.click()
        tab.fill(P.INSTALL_REPO_SEARCH, name)
        tab.locator(P.INSTALL_REPO_OPTION.format(repo=name)).first.click()
    br.save(tab, "github-install")
    tab.click(P.INSTALL_SUBMIT)
    settle(tab)
    sign_in(br, tab)
    br.save(tab, "github-installed")


def gh_app(br: Browser, repo: str, host: str = "") -> int:
    page = accounts(br, repo, host)
    base = br.gw.base
    bid = _binding(page, base, repo)
    known = {r["id"] for r in made.read(br.run) if r.get("kind") == "app"}

    def apps() -> list[dict]:
        return _api(page, base, f"/accounts/github/pass?binding={quote(bid)}").get("apps") or []

    def keep(a: dict) -> None:
        slug = str(a.get("login") or "").removesuffix("[bot]")
        if slug and slug not in known:
            made.add(br.run, "app", slug, forge="github", by="trial-browser.py")
            known.add(slug)

    for _ in range(12):
        now = apps()
        for a in now:
            keep(a)
        todo = [a for a in now if a.get("state") != "ready"]
        if not todo:
            br.save(page, "gh-app")
            for a in now:
                print(f"{a.get('login') or a.get('name')}: ready")
            return 0
        a = todo[0]
        state = a.get("state")
        if state in APP_STATES_STOP:
            br.save(page, "gh-app-stopped")
            raise Fail(f"the App {a.get('name')} is {state}: the page says what the person must do")
        if state == "waiting_install" and a.get("install_url"):
            tab = br.ctx.new_page()
            tab.goto(a["install_url"], wait_until="domcontentloaded")
            install(br, tab, repo)
            tab.close()
        else:
            page.locator(P.GH_START).first.wait_for(state="visible", timeout=60_000)
            with br.ctx.expect_page(timeout=60_000) as got:
                page.locator(P.GH_START).first.click()
            tab = got.value
            tab.wait_for_load_state("domcontentloaded")
            tab.locator(P.GH_FORM_SEND).wait_for(state="visible", timeout=60_000)
            br.save(tab, "gh-form")
            tab.click(P.GH_FORM_SEND)
            tab.wait_for_url(re.compile(r"^https://github\.com/"), timeout=60_000)
            sign_in(br, tab)
            tab.locator(P.CREATE_APP).wait_for(state="visible", timeout=60_000)
            br.save(tab, "github-create")
            tab.click(P.CREATE_APP)
            # GitHub sends the browser to the gateway, which sends it on to the install page.
            tab.wait_for_url(re.compile(r"/installations/new"), timeout=120_000)
            for x in apps():
                keep(x)
            install(br, tab, repo)
            tab.close()
        end = time.monotonic() + 180
        while time.monotonic() < end:
            if next((x for x in apps() if x.get("name") == a.get("name")), {}).get("state") == "ready":
                break
            page.wait_for_timeout(2000)
        else:
            raise Fail(f"the App {a.get('name')} did not read ready")
    raise Fail("the pass did not end")


def gh_app_delete(br: Browser, slug: str) -> int:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        raise Fail("an App's slug: lowercase letters, digits and dashes")
    page = br.ctx.new_page()
    url = P.SETTINGS_ADVANCED.format(slug=slug)
    resp = page.goto(url, wait_until="domcontentloaded")
    if sign_in(br, page):
        # The first answer was a sign-in page: what counts is the App page's own answer now.
        resp = page.goto(url, wait_until="domcontentloaded")
        sign_in(br, page)
    if not page.locator(P.DELETE_OPEN).count():
        br.save(page, "github-delete-none")
        if resp is not None and resp.status == 404:
            print(f"{slug}: gone")
            return 0
        raise Fail(f"the settings page of {slug} has no delete button")
    page.click(P.DELETE_OPEN)
    dialog = page.locator(P.DELETE_DIALOG).first
    dialog.wait_for(state="visible")
    m = re.search(P.DELETE_NAME_RE, dialog.inner_text())
    if not m:
        br.save(page, "github-delete-dialog")
        raise Fail("the delete dialog does not say which name to type")
    dialog.locator(P.DELETE_CONFIRM_INPUT).fill(m.group(1))
    br.save(page, "github-delete")
    dialog.locator(P.DELETE_CONFIRM).click()
    settle(page)
    sign_in(br, page)
    br.save(page, "github-deleted")
    if not page.url.split("?")[0].rstrip("/").endswith("/settings/apps"):
        raise Fail(f"github.com did not go back to the list of Apps after the delete of {slug}")
    print(f"{slug}: deleted")
    return 0


# ---------------------------------------------------------------- the application under test

def loopback(url: str) -> str:
    """*url* when it is an http address on this machine with a port, else Fail: `shot` opens
    only the application a check started (operation 1, it#c3), never a page off this machine."""
    u = urlsplit(url)
    try:
        port = u.port
    except ValueError:
        port = None
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost") or not port or u.username or u.password:
        raise Fail("shot takes http://127.0.0.1:<port>/<path> only: the application under test on this machine")
    return url


def shot(br: Browser, url: str) -> int:
    """The screenshot and text of one page of the application under test; prints the
    screenshot's path. The application is code the agent under test wrote, and cookies ignore
    the port: so it opens in a fresh context, without the person's storage (the dashboard's
    session, github.com's), never saved, and every request off its own origin is aborted."""
    want = origin(loopback(url))
    ctx = br._b.new_context(viewport={"width": 1400, "height": 900})
    try:
        ctx.set_default_timeout(30_000)
        ctx.route(re.compile(r"^.*$"), lambda route: route.continue_() if origin(route.request.url) == want
                  else route.abort())
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded")
        settle(page)
        print(br.save(page, "app"))
    finally:
        ctx.close()
    return 0


# ---------------------------------------------------------------- the run's pictures (#256)

PICTURE_SIZE = {"width": 1440, "height": 900}
PICTURE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
# A one-time sign-in link, an OAuth code or state, or a token's shape (it#k1's patterns).
ONE_TIME = re.compile(r"[?&#](token|code|state)=[^&#\s]+")
KEY_SHAPES = [re.compile(p) for p in (r"glpat-[A-Za-z0-9_-]{16,}", r"gh[sp]_[A-Za-z0-9]{30,}",
                                      r"github_pat_[A-Za-z0-9_]{30,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                                      r"token=[A-Za-z0-9._~-]{12,}")]


def code_hosts() -> set[str]:
    """The code hosts a picture may show: github.com and the stand's GitLab (GITLAB_URL)."""
    out = {"https://github.com"}
    if os.environ.get("GITLAB_URL"):
        out.add(origin(os.environ["GITLAB_URL"]))
    return out


def picture_target(url: str, name: str, forge: str, gw: "Gateway | None") -> str:
    """Why a named picture may not be taken, as Fail; else the origin it goes to."""
    if forge not in ("gitlab", "github"):
        raise Fail("a named shot needs --forge gitlab|github: the pictures' folder names the code host")
    if not PICTURE_NAME.match(name):
        raise Fail(f"{name!r} is no picture name: lower-case letters, digits and hyphens")
    if ONE_TIME.search(url):
        raise Fail("the address holds a one-time link, code or state: no picture of it")
    want = origin(url)
    if gw is not None and want == origin(gw.base):
        return want
    if want in code_hosts():
        return want
    raise Fail(f"{redact(url)} is neither the gateway's page (--root/--port or --home) nor the code host's")


def _keys() -> list[str]:
    """The person's own keys this browser may type, to make sure no picture shows one."""
    out = []
    for name in SECRETS:
        try:
            v = secret(name)
        except Fail:
            continue
        if len(v) >= 8:
            out.append(v)
    return out


def picture(br: Browser, url: str, name: str, forge: str) -> int:
    """A named picture of the run: <run>/shots-<forge>/NN-<name>.png; prints its path."""
    want = picture_target(url, name, forge, br.gw)
    if br.gw is not None and want == origin(br.gw.base):
        u = urlsplit(url)   # the `#` part names the dashboard's page (#/settings/repo, #/setup)
        page = br.dashboard((u.path or "/") + (f"?{u.query}" if u.query else "") + (f"#{u.fragment}" if u.fragment else ""))
        page_ready(page, url, name)
    else:
        page = br.ctx.new_page()
        page.goto(url, wait_until="domcontentloaded")
        settle(page)
        if gl_sign_in(br, page):
            # #459: signed in as the person; the page asked, once more.
            page.goto(url, wait_until="domcontentloaded")
            settle(page)
        loaded(page)
    page.set_viewport_size(PICTURE_SIZE)
    page.emulate_media(color_scheme="light")
    settle(page, 5)
    before_picture(page, name)
    # #458: the page as it is now, not as it was before the resize: its loading frame gone and
    # its own mark drawn (`04-radar-in-work` was the loading frame of #/issues).
    try:
        loaded(page)
    except Fail:
        if br.video:
            br.video.refuse("shot refused the page")
        page.close()
        raise Fail(f"the picture {name!r}: {redact(url)} still shows its loading frame") from None
    if br.gw is not None and want == origin(br.gw.base):
        page_ready(page, url, name)
    if is_sign_in(page.url):
        # #458: 06, 08 and 09 of run 4 were the code host's sign-in page, and it#k4 passed them.
        where = redact(page.url)
        if br.video:
            br.video.refuse("shot refused the page")
        page.close()
        raise Fail(f"the picture {name!r}: the code host shows its sign-in page ({where}), not the page asked; "
                   "no picture of it")
    try:
        text = page.inner_text("body", timeout=5000)
    except Exception:  # noqa: BLE001 - a page with no text
        text = ""
    if shows_secret(page.url, text, _keys() + run_keys(br.run)):
        if br.video:
            br.video.refuse("shot refused the page")
        where = redact(page.url)
        page.close()        # closed first: a command that stops saves the pages still open (Browser.__exit__)
        raise Fail(f"the page shows a one-time link or a key: no picture of {where}")
    d = private_dir(br.run / f"shots-{forge}")
    n = len(list(d.glob("*.png"))) + 1
    dest = d / f"{n:02d}-{name}.png"
    capture(page, dest, name)
    os.chmod(dest, 0o600)
    # The address the picture shows, for it#k4 (#458): a sign-in page is never a picture.
    shown = dest.with_suffix(".url")
    shown.write_text(redact(page.url) + "\n", encoding="utf-8")
    os.chmod(shown, 0o600)
    print(dest)
    return 0


#: The paths of the code hosts' sign-in pages: GitLab's, github.com's.
SIGN_IN_PATHS = ("/users/sign_in", "/login", "/session", "/sessions/two-factor")


def is_sign_in(url: str) -> bool:
    """*url* is a code host's sign-in page (GitLab ``/users/sign_in``, github.com ``/login``)."""
    path = urlsplit(url).path.rstrip("/")
    return any(path == p or path.endswith(p) for p in SIGN_IN_PATHS)


def page_mark(url: str) -> str:
    """The mark of the app's page *url* names (browser_pages.PAGE_MARKS), or ""."""
    frag = "#" + urlsplit(url).fragment
    for place, mark in P.PAGE_MARKS.items():
        if frag == place or frag.startswith((place + "/", place + "?")):
            return mark
    return ""


def page_ready(page, url: str, name: str) -> None:
    """The picture's page is the one asked and it shows its own mark (#303, item 7): `shot` of
    `#/settings/repo` saved the loading frame, and one of the app's address saved another page."""
    mark = page_mark(url)
    if mark:
        try:
            page.locator(mark).first.wait_for(state="visible", timeout=min(60, wait_secs()) * 1000)
        except Exception:  # noqa: BLE001 - never drawn: no picture of a half-drawn page
            page.close()
            raise Fail(f"the picture {name!r}: {redact(url)} did not show its page ({mark})") from None
    if not same_place(page.url, url):
        shown = redact(page.url)
        page.close()
        raise Fail(f"the picture {name!r}: the page shown is {shown}, not {redact(url)}")


def picture_region(name: str) -> str:
    """The selector of the region the trial's list gives a picture of this name, or "" (#267)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial_pictures", Path(__file__).resolve().parent / "checks" / "pictures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    region = mod.region(name)
    if region and region not in P.REGIONS:
        raise Fail(f"the picture {name!r} names the region {region!r}, which browser_pages.REGIONS does not have")
    return P.REGIONS.get(region, "")


def before_picture(page, name: str, timeout_ms: int = 120_000) -> None:
    """A picture of a button's result (browser_pages.BEFORE): press the button in this page
    session, wait until its result shows and scroll to it. The result is not kept, so a page
    opened again would not show it (review of !332)."""
    if name not in P.BEFORE:
        return
    button, done = P.BEFORE[name]
    page.locator(button).first.click()
    try:
        page.locator(done).first.wait_for(state="visible", timeout=timeout_ms)
    except Exception as e:  # noqa: BLE001 - the result never showed: no picture of the wrong state
        raise Fail(f"the picture {name!r}: pressed {button}, but {done} did not show") from e
    page.locator(done).first.scroll_into_view_if_needed()
    settle(page, 2)


def capture(page, dest: Path, name: str) -> None:
    """The picture: the whole 1440x900 view, or only the region the trial's list names for it."""
    sel = picture_region(name)
    if sel:
        page.locator(sel).first.screenshot(path=str(dest))
    else:
        page.screenshot(path=str(dest), full_page=False)


def shows_secret(url: str, text: str, keys: list[str]) -> bool:
    """The page's address holds a one-time link, or its text a key or a key's shape."""
    return bool(ONE_TIME.search(url) or any(p.search(text) for p in KEY_SHAPES) or any(k in text for k in keys))


# ---------------------------------------------------------------- the run's video (#443)

FILM = "trial.webm"
#: NN-<command>[-<step>][-p<k>].webm: the k-th page of a command that opened more than one.
VIDEO_FILE = re.compile(r"^(?P<n>\d{2,})-[a-z0-9-]+?(?:-p(?P<k>\d+))?\.webm$")
FORGES = ("gitlab", "github")


def playwright_ffmpeg() -> Path | None:
    """The ffmpeg `playwright install` puts beside Chromium (ffmpeg-<n>/ffmpeg-<os>), the newest."""
    roots = [Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"])] if os.environ.get("PLAYWRIGHT_BROWSERS_PATH") else []
    roots += [Path.home() / ".cache" / "ms-playwright", Path.home() / "Library" / "Caches" / "ms-playwright"]
    for root in roots:
        found = [p for p in root.glob("ffmpeg-*/ffmpeg-*") if p.is_file() and os.access(p, os.X_OK)]
        if found:
            return max(found, key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0))
    return None


def video_on() -> bool:
    v = os.environ.get("TRIAL_VIDEO", "")
    return v == "1" if v in ("0", "1") else playwright_ffmpeg() is not None


class Video:
    """The video of one command: Playwright records each page of the person's context into
    <run>/video-<forge>/.rec/; when the command ends the files become NN-<command>[-<step>].webm,
    or are deleted, with a line in skipped.txt, when the command handled a key or a one-time link."""

    def __init__(self, run: Path, forge: str, command: str, step: str = ""):
        self.dir = run / f"video-{forge}"
        self.label = command + (f"-{step}" if step else "")
        self.refused = ""
        self.pages: list = []

    def refuse(self, why: str) -> None:
        self.refused = self.refused or why

    def saved(self) -> None:
        """The pages' video files, read while Playwright still runs (its context closed)."""
        files = []
        for v in self.pages:
            try:
                p = Path(v.path()) if v else None
            except Exception:  # noqa: BLE001 - a page that never drew
                p = None
            if p and p.is_file():
                files.append(p)
        self.pages = files

    def staging(self) -> Path:
        return private_dir(private_dir(self.dir) / ".rec")

    def number(self) -> int:
        """The next step number: after every video and every skipped line of the folder."""
        names = [f.name for f in self.dir.iterdir()]
        skipped = self.dir / "skipped.txt"
        if skipped.exists():
            names += skipped.read_text(encoding="utf-8").splitlines()
        return 1 + max((int(m.group(1)) for x in names if (m := re.match(r"^(\d+)-", x))), default=0)

    def finish(self) -> list[Path]:
        stem = f"{self.number():02d}-{self.label}"
        files = [p for p in self.pages if isinstance(p, Path)]
        out = []
        if self.refused:
            for f in files:
                f.unlink(missing_ok=True)
            with open(self.dir / "skipped.txt", "a", encoding="utf-8") as fh:
                fh.write(f"{stem}: no video, {self.refused}\n")
            os.chmod(self.dir / "skipped.txt", 0o600)
        else:
            for k, f in enumerate(files, 1):
                dest = self.dir / f"{stem}{f'-p{k}' if k > 1 else ''}.webm"
                os.replace(f, dest)
                os.chmod(dest, 0o600)
                out.append(dest)
        for f in (self.dir / ".rec").iterdir():   # what a page left half-written
            f.unlink(missing_ok=True)
        (self.dir / ".rec").rmdir()
        return out


def video_parts(d: Path) -> list[Path]:
    """The videos of a folder in step order (not the joined one)."""
    found = [(int(m.group("n")), int(m.group("k") or 1), f) for f in d.iterdir()
             if f.name != FILM and (m := VIDEO_FILE.match(f.name))]
    return [f for _, _, f in sorted(found)]


# WebM is Matroska: elements of an id, a size and the data, https://www.matroska.org/technical/elements.html.
# Playwright's own ffmpeg has no concat demuxer, no concat filter and no image decoder, so it cannot
# join; the files it wrote for one run share the codec and the size, and are joined by putting
# every file's clusters, their times moved on, after the first file's header and tracks.
EBML_HEAD, SEGMENT, INFO, TRACKS, CLUSTER, CUES = 0x1A45DFA3, 0x18538067, 0x1549A966, 0x1654AE6B, 0x1F43B675, 0x1C53BB6B
TIME_SCALE, DURATION, CLUSTER_TIME, SIMPLE_BLOCK, BLOCK_GROUP, BLOCK = 0x2AD7B1, 0x4489, 0xE7, 0xA3, 0xA0, 0xA1
TRACK_ENTRY, TRACK_NUMBER, CODEC_ID, VIDEO_SETTINGS, FRAME_NS = 0xAE, 0xD7, 0x86, 0xE0, 0x23E383
#: A cluster's position and the previous cluster's size: wrong once the clusters move.
CLUSTER_PLACE = (0xA7, 0xAB)
LEVEL1 = {0x114D9B74, INFO, TRACKS, CLUSTER, CUES, 0x1254C367, 0x1941A469, 0x1043A770}


def _vint(b: bytes, i: int, size: bool = True) -> tuple[int, int, bool]:
    """(value, length, unknown size) of the variable-length number at b[i]; an id keeps its marker."""
    if i >= len(b) or not b[i]:
        raise Fail("a video is not a WebM file")
    n = 9 - b[i].bit_length()
    v = b[i] & ((1 << (8 - n)) - 1) if size else b[i]
    for k in range(1, n):
        v = (v << 8) | b[i + k]
    return v, n, size and v == (1 << (7 * n)) - 1


def _elements(b: bytes, i: int, end: int):
    """(id, start, data, end) of each element in b[i:end]. A segment of unknown size runs to the
    end of the file; a cluster of unknown size to the next element of the segment's level."""
    while i < end:
        eid, n, _ = _vint(b, i, size=False)
        size, m, unknown = _vint(b, i + n)
        data = i + n + m
        if not unknown:
            j = data + size
        elif eid == SEGMENT:
            j = end
        else:
            j = data
            while j < end:
                cid, cn, _ = _vint(b, j, size=False)
                if cid in LEVEL1:
                    break
                csize, cm, cunknown = _vint(b, j + cn)
                if cunknown:
                    raise Fail("a video has nested elements of unknown size")
                j += cn + cm + csize
        if j > end:
            raise Fail("a video is cut short")
        yield eid, i, data, j
        i = j


def _el(eid: int, payload: bytes) -> bytes:
    """An element: its id, its size in the fewest bytes that hold it (all ones means unknown), its data."""
    n = next(k for k in range(1, 9) if len(payload) < (1 << (7 * k)) - 1)
    size = ((1 << (7 * n)) | len(payload)).to_bytes(n, "big")
    return eid.to_bytes((eid.bit_length() + 7) // 8, "big") + size + payload


def _uint(b: bytes) -> int:
    return int.from_bytes(b, "big")


def _webm(path: Path) -> dict:
    """What the join needs of one file: its header, its info and tracks, its clusters and its length."""
    import struct
    b = path.read_bytes()
    f = {"head": b"", "info": [], "tracks": b"", "sig": None, "clusters": [], "scale": 1_000_000,
         "frame_ns": 40_000_000, "duration": 0.0}
    seg = None
    for eid, s, d, e in _elements(b, 0, len(b)):
        if eid == EBML_HEAD:
            f["head"] = b[s:e]
        elif eid == SEGMENT:
            seg = (d, e)
    if not f["head"] or not seg:
        raise Fail(f"{path.name} is not a WebM file")
    last = 0
    for eid, s, d, e in _elements(b, *seg):
        if eid == INFO:
            for cid, cs, cd, ce in _elements(b, d, e):
                if cid == TIME_SCALE:
                    f["scale"] = _uint(b[cd:ce])
                if cid == DURATION:
                    f["duration"] = struct.unpack(">f" if ce - cd == 4 else ">d", b[cd:ce])[0]
                else:
                    f["info"].append(b[cs:ce])
        elif eid == TRACKS:
            f["tracks"] = b[s:e]
            sig = []
            for tid, _, td, te in _elements(b, d, e):
                if tid == TRACK_ENTRY:
                    for cid, cs, cd, ce in _elements(b, td, te):
                        if cid in (TRACK_NUMBER, CODEC_ID, VIDEO_SETTINGS):
                            sig.append(b[cs:ce])
                        if cid == FRAME_NS:
                            f["frame_ns"] = _uint(b[cd:ce])
            f["sig"] = b"".join(sig)
        elif eid == CLUSTER:
            time, rest = 0, []
            for cid, cs, cd, ce in _elements(b, d, e):
                if cid == CLUSTER_TIME:
                    time = _uint(b[cd:ce])
                elif cid not in CLUSTER_PLACE:
                    rest.append(b[cs:ce])
                    block = None
                    if cid == SIMPLE_BLOCK:
                        block = cd
                    elif cid == BLOCK_GROUP:
                        block = next((gd for gid, _, gd, _ in _elements(b, cd, ce) if gid == BLOCK), None)
                    if block is not None:
                        _, tn, _ = _vint(b, block)
                        last = max(last, time + int.from_bytes(b[block + tn:block + tn + 2], "big", signed=True))
            f["clusters"].append((time, rest))
    if not f["clusters"] or f["sig"] is None:
        raise Fail(f"{path.name} has no frames")
    # Its length in ticks of its scale: the last frame's time and that frame, or the file's own duration.
    f["length"] = max(last + max(1, f["frame_ns"] // f["scale"]), int(f["duration"]))
    return f


def join_webm(parts: list[Path], dest: Path, speed: int = 1) -> float:
    """The parts one after the other in one WebM file, its first frame the first part's. With
    *speed* over 1 every time is that many times shorter: the info's time scale (nanoseconds a
    tick) is divided by it, so no frame is touched. Returns the speed the scale gives."""
    import struct
    files = [_webm(p) for p in parts]
    first = files[0]
    for p, f in zip(parts, files):
        if f["scale"] != first["scale"] or f["sig"] != first["sig"]:
            raise Fail(f"{p.name} is not of the same codec, size or time scale as {parts[0].name}: no join")
    clusters, at = [], 0
    for f in files:
        for time, rest in f["clusters"]:
            t = time + at
            clusters.append(_el(CLUSTER, _el(CLUSTER_TIME, t.to_bytes(max(1, (t.bit_length() + 7) // 8), "big"))
                                + b"".join(rest)))
        at += f["length"]
    scale = max(1, round(first["scale"] / max(1, speed)))
    kept = [e for e in first["info"] if _vint(e, 0, size=False)[0] != TIME_SCALE]
    info = _el(INFO, _el(TIME_SCALE, scale.to_bytes((scale.bit_length() + 7) // 8, "big")) + b"".join(kept)
               + _el(DURATION, struct.pack(">d", float(at))))
    write = dest.with_name(f".{dest.name}.part")
    fd = os.open(write, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(first["head"] + _el(SEGMENT, info + first["tracks"] + b"".join(clusters)))
    os.replace(write, dest)
    return first["scale"] / scale


#: The longest film (#454): a trial of an hour and a half is sped up to this.
FILM_MAX_SECS = 300
#: The frames a second the film is made again at with Playwright's ffmpeg: a sped-up film keeps
#: one frame of every *speed*, so it is a few megabytes.
FILM_FPS = 25
#: The largest film (#458): run 4's 4 min 45 s at full speed was 56 MB.
FILM_MAX_BYTES = 20 * 1024 * 1024
#: The highest bit rate the film is made again at, in bits a second.
FILM_MAX_BITRATE = 1_000_000


def film_length_secs(parts: list[Path]) -> float:
    """The parts' length together, in seconds."""
    return sum(f["length"] * f["scale"] for f in map(_webm, parts)) / 1e9


def film_bitrate(secs: float) -> int:
    """The bit rate that keeps a film of *secs* seconds under FILM_MAX_BYTES, with a tenth to
    spare for the container, at most FILM_MAX_BITRATE."""
    return max(50_000, min(FILM_MAX_BITRATE, int(FILM_MAX_BYTES * 8 * 0.9 / max(1.0, secs))))


def fewer_frames(src: Path, secs: float = 0.0) -> str:
    """*src* made again at FILM_FPS frames a second with Playwright's ffmpeg (VP9), at the bit rate
    that keeps a film of *secs* seconds under FILM_MAX_BYTES, kept only when it is smaller; the
    note says which. No ffmpeg: *src* stays as it is."""
    ff = playwright_ffmpeg()
    if not ff:
        return "Playwright's ffmpeg is not installed, so every frame is kept"
    out = src.with_name(f".{src.stem}-fps.webm")
    rate = film_bitrate(secs) if secs else FILM_MAX_BITRATE
    r = subprocess.run([str(ff), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-r", str(FILM_FPS),
                        "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-b:v", str(rate), str(out)],
                       capture_output=True, text=True, timeout=3600)
    if r.returncode or not out.is_file() or not out.stat().st_size:
        out.unlink(missing_ok=True)
        return f"ffmpeg could not make it again (exit {r.returncode}), so every frame is kept"
    if out.stat().st_size >= src.stat().st_size:
        out.unlink()
        return f"made again at {FILM_FPS} frames a second it was not smaller, so every frame is kept"
    os.chmod(out, 0o600)
    os.replace(out, src)
    return f"made again at {FILM_FPS} frames a second"


def film(run: Path, forge: str = "") -> int:
    """Each video folder's commands, in step order, joined into trial.webm and sped up to at most
    FILM_MAX_SECS (#454); prints its path, size, length and speed. It is never larger than the
    parts it is made of."""
    dirs = [run / f"video-{forge}"] if forge else sorted(run.glob("video-*"))
    dirs = [d for d in dirs if d.is_dir()]
    if not dirs:
        raise Fail("the run has no video folder: the commands record with TRIAL_VIDEO=1 and --forge or TRIAL_FORGE")
    for d in dirs:
        parts = video_parts(d)
        if not parts:
            raise Fail(f"{d.name}/ has no video of a command")
        dest = d / FILM
        secs = film_length_secs(parts)
        speed = join_webm(parts, dest, max(1, math.ceil(secs / FILM_MAX_SECS)))
        note = ""
        if speed > 1 or dest.stat().st_size > FILM_MAX_BYTES:
            # #458: a film at full speed is made again too when it is over FILM_MAX_BYTES.
            note = "; " + fewer_frames(dest, secs / speed)
        size = dest.stat().st_size
        print(f"{dest} {size / 1048576:.1f} MB, {len(parts)} part(s), "
              f"{secs / 60:.1f} min at {speed:.3g}x speed: {secs / speed / 60:.1f} min{note}")
        if size > FILM_MAX_BYTES:
            raise Fail(f"{dest.name} is {size / 1048576:.1f} MB, more than {FILM_MAX_BYTES // 1048576} MB: "
                       "install Playwright's ffmpeg (`uv run --with playwright playwright install chromium`) "
                       "and run film again")
    return 0


# ---------------------------------------------------------------- the command line

def usage(msg: str = "") -> int:
    if msg:
        print(f"trial-browser.py: {msg}", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    args, opts, pos = list(argv[1:]), {}, []
    valued = ("--run", "--root", "--home", "--port", "--user-home", "--repo", "--host", "--secret", "--submit",
              "--forge", "--page", "--open", "--step", "--name", "--issue")
    many = {"--set": [], "--key": []}   # fill: each may come more than once
    while args:
        a = args.pop(0)
        if a in valued or a in many:
            if not args:
                return usage(f"{a} needs a value")
            if a in many:
                many[a].append(args.pop(0))
            else:
                opts[a] = args.pop(0)
        elif a in ("-h", "--help"):
            return usage()
        elif a == "--until-idle":
            opts[a] = "1"
        else:
            pos.append(a)
    if not pos:
        return usage("no command")
    cmd, rest = pos[0], pos[1:]
    run = opts.get("--run") or os.environ.get("TRIAL_RUN", "")
    if not run:
        return usage("no run folder: --run or TRIAL_RUN")
    if "--root" in opts and "--home" in opts:
        return usage("--root or --home, not both")
    port = opts.get("--port", "0")
    if not port.isdigit():
        return usage("--port is a number")
    try:
        gw = None
        if "--root" in opts:
            if not int(port):
                return usage("--root needs --port")
            gw = Gateway(root=opts["--root"], port=int(port))
        elif "--home" in opts:
            gw = Gateway(home=opts["--home"], port=int(port), user_home=opts.get("--user-home", ""))
        elif cmd not in ("gh-app-delete", "open-next", "shot", "film"):
            return usage(f"{cmd} needs the gateway: --root and --port, or --home")
        need = {"say": 1, "read": 0, "open-next": 0, "type-key": 1, "gl-accounts": 0, "gh-app": 0, "gh-app-delete": 1,
                "shot": 1, "use-factory": 0, "press": 1, "fill": 1, "film": 0, "add-crew": 0, "design": 0,
                "hand-over": 0, "needs-you-chat": 0}
        if cmd not in need and cmd != "approvers":
            return usage(f"no command {cmd!r}")
        if cmd == "shot" and len(rest) == 2:
            need["shot"] = 2            # the named picture of the run
        if cmd == "approvers":
            if not rest:
                return usage("approvers takes one or more logins")
        elif len(rest) != need[cmd]:
            return usage(f"{cmd} takes {need[cmd]} argument(s)")
        if cmd == "add-crew" and not opts.get("--name"):
            return usage("add-crew needs --name <name>")
        if cmd in ("gl-accounts", "gh-app", "use-factory", "approvers", "add-crew", "design", "hand-over",
                   "needs-you-chat") and not opts.get("--repo"):
            return usage(f"{cmd} needs --repo <path>")
        if cmd in ("design", "hand-over", "needs-you-chat") and not opts.get("--issue", "").isdigit():
            return usage(f"{cmd} needs --issue <n>")
        if cmd == "use-factory" and not opts.get("--host"):
            return usage("use-factory needs --host <the forge's host>")
        if cmd == "type-key" and not opts.get("--secret"):
            return usage("type-key needs --secret <name>")
        if (many["--set"] or many["--key"]) and cmd != "fill":
            return usage("--set and --key are for fill")
        if cmd == "fill" and not (many["--set"] or many["--key"] or opts.get("--submit")):
            return usage("fill needs --set <field>=<text>, --key <field>=<name> or --submit <button>")
        if opts.get("--until-idle") and (cmd != "press" or opts.get("--page")):
            return usage("--until-idle is for press on the chat (no --page)")
        if cmd in ("press", "fill") and opts.get("--page"):
            gateway_path(opts["--page"])   # refused before a browser starts
        if cmd == "fill":
            for v in many["--key"]:
                if v.partition("=")[2] not in SECRETS:
                    return usage(f"--key takes <field>=<{'|'.join(SECRETS)}>")
        if cmd == "shot" and len(rest) == 1:
            loopback(rest[0])           # refused before a browser starts
        if cmd == "shot" and len(rest) == 2:
            picture_target(rest[0], rest[1], opts.get("--forge", ""), gw)   # refused before a browser starts
        forge = opts.get("--forge") or os.environ.get("TRIAL_FORGE", "")
        step = opts.get("--step") or os.environ.get("TRIAL_STEP", "")
        if step and not PICTURE_NAME.match(step):
            return usage(f"{step!r} is no step name: lower-case letters, digits and hyphens")
        private_dir(Path(run))
        if cmd == "film":
            return film(Path(run), forge if forge in FORGES else "")
        video = None
        if forge in FORGES and video_on():
            video = Video(Path(run), forge, cmd, step)
            if cmd == "type-key":
                video.refuse("type-key types a key")
        with Browser(Path(run), gw, video) as br:
            if cmd == "say":
                return say(br, rest[0])
            if cmd == "read":
                return read(br)
            if cmd == "press" and opts.get("--until-idle"):
                return press_until_idle(br, rest[0])
            if cmd == "press":
                return press(br, rest[0], opts.get("--page", ""))
            if cmd == "fill":
                return fill(br, rest[0], many["--set"], many["--key"], opts.get("--submit", ""), opts.get("--page", ""),
                            opts.get("--open", ""))
            if cmd == "open-next":
                return open_next(br)
            if cmd == "type-key":
                return type_key(br, rest[0], opts["--secret"], opts.get("--submit", ""))
            if cmd == "gl-accounts":
                return gl_accounts(br, opts["--repo"], opts.get("--host", ""))
            if cmd == "gh-app":
                return gh_app(br, opts["--repo"], opts.get("--host", ""))
            if cmd == "shot" and len(rest) == 2:
                return picture(br, rest[0], rest[1], opts["--forge"])
            if cmd == "shot":
                return shot(br, rest[0])
            if cmd == "use-factory":
                return use_factory(br, opts["--repo"], opts["--host"])
            if cmd == "approvers":
                return approvers(br, opts["--repo"], opts.get("--host", ""), rest)
            if cmd == "add-crew":
                return add_crew(br, opts["--repo"], opts.get("--host", ""), opts["--name"])
            if cmd == "design":
                return design(br, opts["--repo"], opts.get("--host", ""), opts["--issue"])
            if cmd == "hand-over":
                return hand_over(br, opts["--repo"], opts.get("--host", ""), opts["--issue"])
            if cmd == "needs-you-chat":
                return needs_you_chat(br, opts["--repo"], opts.get("--host", ""), opts["--issue"])
            return gh_app_delete(br, rest[0])
    except Fail as e:
        print(f"trial-browser.py {cmd}: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - Playwright's errors name the address, which may hold the link
        first = (str(e).strip().splitlines() or [""])[0]
        print(f"trial-browser.py {cmd}: {type(e).__name__}: {redact(first)[:300]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

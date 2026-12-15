"""Make and delete the throwaway repository of one life-cycle trial
(``docs/designs/lifecycle-stand.md``, step 4; "Where the trial's repositories live", S1 to S3).

    trial-repo.sh new    --forge gitlab|github --mode empty|kaboo --id <trial id> --run <dir> [--kaboo-src <dir>]
    trial-repo.sh delete --forge gitlab|github --id <trial id>

GitLab: ``<group>/trial-<id>`` on the stand (``GITLAB_URL``), made and deleted with the seed
owner token (``<stand>/<host>.seed-owner-token``), with ``ee-operator`` (the trial's person) as
Maintainer. ``<group>`` is ``trial_group`` of ``<stand>/stand.yaml``, the stand's existing group
(``ee-trial`` when the file names none); both commands print which group they use, and a group
the stand does not have is refused by name; the seed's ``ee-probe`` gets a warning that names
``ee-trial`` (its role tokens reach every project there). GitHub: ``<login>/trial-<id>``, private, with the
token of ``<stand>/github.yaml``.

``new``: ``empty`` is the forge's one README commit and nothing else (operation 1's start reads
only that commit); ``kaboo`` pushes Ka-Boo's tag ``kaboo_tag`` of ``<stand>/stand.yaml``, else the
kit's own ``KABOO_TAG`` (the command says which), from
``--kaboo-src`` (a checkout; default ``KABOO_SRC``, else ``kaboo_src`` of ``stand.yaml``; on GitLab
with neither, ``kaboo_project`` of ``stand.yaml``, default ``KABOO_PROJECT``, cloned from the stand
with the person's token into ``<run>/kaboo-src``, its tag or else the commit before the seed; the
command says which source) as ``main`` and adds ``docs/trial.md`` ("The test issue"). Every repository carries the trial's marker in its description (``MARKER``). On GitLab a runner must be online for the
project, or ``new`` fails naming it. The repository is written to ``<run>/made.jsonl`` before it
is made, and its path is printed.

``new --installed-by <installer bundle>`` (operation 3, GitLab, ``--mode kaboo``) makes the
repository as a release before the move left it: Ka-Boo's tag and ``docs/trial.md``, then that
bundle's own ``tools/upgrade.py`` run on it (its copy in ``factory/``), ``factory/ci.gitlab.yml``
and ``factory/triage-prompt.md`` from its templates, ``.gitlab-ci.yml`` including the first, a
``factory.yml`` gating ``factory/**`` (the stand's ``factory.yml.in``) and a journal file at the
``.kcfactory/`` root, pushed as ``main``. The stages the factory's jobs use are added to the
repository's ``stages:`` when it declares its own (as configure does), and ``new`` waits for
main's first pipeline and refuses with one line when it is not green (``TRIAL_PIPELINE_WAIT``
seconds, 1800 by default). ``main`` is then protected (push No one, merge Maintainers). Its role accounts are one project access token each (the trial group has no group
token), and ``<run>/also/binding/`` gets the binding the tester applies on factory gateway 1:
``ee-config.yaml`` from ``legacy-binding.yaml.in`` and its ``secrets.yaml`` (0600). A bundle
whose release installs ``.kcfactory/`` is refused. ``--installed-by-tag [<tag>]`` (default
``beta-0.1``, #447) takes that release from a tag of the installer checkout (``--installer-src``,
default the one this kit is in) with ``git archive``, so no bundle file is needed.

``delete`` removes it for good: on GitLab a project that is only marked for deletion gets a second
``DELETE`` with ``permanently_remove=true&full_path=<path>``. A repository that is gone already
changes nothing. Only ``<namespace>/trial-<id>`` is ever deleted.

``<stand>`` is ``~/issue-radar-ee-stand`` (``TRIAL_STAND``); ``<run>`` is ``--run`` or
``$TRIAL_RUN``. Secret files must be 0600 and their folder 0700. No token is printed or put on a
command line: git gets it as an HTTP header through its environment. ``--api-base`` and
``TRIAL_GIT_BASE`` point the tool at a loopback fake forge and local repositories (tests).
Standard library only.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
import datetime

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import made  # noqa: E402

GROUP = "ee-trial"              # the group when stand.yaml names no trial_group
MARKER = "Life-cycle trial {id}: a throwaway repository of trial-repo.sh; trial-repo.sh delete removes it."
PERSON = "ee-operator"          # the trial's person on GitLab (secrets.yaml `operator`)
MAINTAINER = 40
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}\Z")
TRIAL_MD = "The greeting is `hello`.\n\nExample: the greeting is `helo`.\n"
GITHUB_API = "https://api.github.com"
GITHUB_GIT = "https://github.com"


#: Ka-Boo's tag with its CI (S3) when ``stand.yaml`` names no ``kaboo_tag``: the ref the stand's
#: factory script pushes too (``testenv/stand-factory``, ``--kaboo-ref``).
KABOO_TAG = "ws-t0.2"

#: The stand's own copy of Ka-Boo (``kaboo_project`` of ``stand.yaml``), cloned with the person's
#: token when no checkout is named (#442, item 2).
KABOO_PROJECT = "ee-probe/ka-boo"
#: The seed's commit message (``testenv/stand-factory/seed.py``, ``SEED_TITLE``): the commit before
#: the first one is Ka-Boo as it was pushed, before the factory's files.
SEED_TITLE = "Seed the factory for Issue Radar EE (testenv/stand-seed.sh)"
#: The seed's group: its role tokens reach every project there (docs/stand.md).
SEED_GROUP = "ee-probe"


class Refused(Exception):
    pass


# ---------------------------------------------------------------- the stand's files

def private_file(path: Path) -> str:
    """The text of a secret file: 0600 in a 0700 folder, the caller's own."""
    if not path.is_file():
        raise Refused(f"no {path}")
    for p, mode in ((path, 0o077), (path.parent, 0o077)):
        st = p.stat()
        if stat.S_IMODE(st.st_mode) & mode or st.st_uid != os.getuid():
            raise Refused(f"{p} must be yours with mode {'0600' if p == path else '0700'}")
    return path.read_text(encoding="utf-8")


def stand_settings(stand: Path) -> dict[str, str]:
    """``<stand>/stand.yaml``: no secret in it ("The secrets"), so not a private file."""
    sy = stand / "stand.yaml"
    return flat_yaml(sy.read_text(encoding="utf-8") if sy.is_file() else "")


def flat_yaml(text: str) -> dict[str, str]:
    """``key: value`` lines (the stand's files are flat), quotes and comments dropped."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*?)\s*$", line)
        if not m:
            continue
        v = m.group(2)
        if v[:1] in "\"'" and v[-1:] == v[:1] and len(v) >= 2:
            v = v[1:-1]
        else:
            v = v.split(" #", 1)[0].strip()
        out[m.group(1)] = v
    return out


# ---------------------------------------------------------------- the forges

class Api:
    def __init__(self, base: str, headers: dict[str, str]):
        self.base, self.headers = base.rstrip("/"), headers
        self.calls: list[tuple[str, str]] = []

    def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, object]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={**self.headers, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        self.calls.append((method, path))
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                status, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        try:
            return status, json.loads(raw) if raw else None
        except ValueError:
            return status, None

    def need(self, method: str, path: str, body: dict | None = None, ok=(200, 201, 202, 204)) -> object:
        status, out = self.call(method, path, body)
        if status not in ok:
            msg = (out or {}).get("message") if isinstance(out, dict) else ""
            raise Refused(f"{method} {path.split('?')[0]}: HTTP {status} {msg or ''}".rstrip())
        return out


def enc(path: str) -> str:
    return urllib.parse.quote(path, safe="")


def push(src: str, ref: str, url: str, user: str, token: str) -> str:
    """Push the commit of *ref* in the git repository *src* as main of *url*. The token goes
    in an HTTP header through git's environment, and git may not follow a redirect with it."""
    basic = base64.b64encode(f"{user}:{token}".encode()).decode()
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "3",
           "GIT_CONFIG_KEY_0": "http.extraHeader", "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
           "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "",
           "GIT_CONFIG_KEY_2": "http.followRedirects", "GIT_CONFIG_VALUE_2": "false"}
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args: str, auth: bool = False) -> str:
            r = subprocess.run(["git", *args], cwd=tmp, env=env if auth else None,
                               capture_output=True, text=True, timeout=600, check=False)
            if r.returncode:
                raise Refused(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")
            return r.stdout.strip()
        git("init", "-q", "--bare", ".")
        git("fetch", "-q", "--no-tags", str(src), f"refs/tags/{ref}")
        sha = git("rev-parse", "FETCH_HEAD^{commit}")
        git("push", "-q", url, f"{sha}:refs/heads/main", auth=True)
    return sha


def _auth_env(user: str, token: str) -> dict[str, str]:
    basic = base64.b64encode(f"{user}:{token}".encode()).decode()
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_COUNT": "3",
            "GIT_CONFIG_KEY_0": "http.extraHeader", "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
            "GIT_CONFIG_KEY_1": "credential.helper", "GIT_CONFIG_VALUE_1": "",
            "GIT_CONFIG_KEY_2": "http.followRedirects", "GIT_CONFIG_VALUE_2": "false"}


def push_head(work: Path, url: str, user: str, token: str) -> None:
    """Push HEAD of the checkout *work* as main of *url*, the token in a header as push() does."""
    r = subprocess.run(["git", "push", "-q", url, "HEAD:refs/heads/main"], cwd=work, env=_auth_env(user, token),
                       capture_output=True, text=True, timeout=600, check=False)
    if r.returncode:
        raise Refused(f"git push failed: {r.stderr.strip()[-300:]}")


# ---------------------------------------------------------------- --installed-by <bundle> (operation 3)

LEGACY = "factory"
#: The installer's tag from before the move (its upgrade.py installs into factory/): the default of
#: --installed-by-tag (#447). v0.2.0 to v0.2.5 all install into .kcfactory/.
LEGACY_TAG = "beta-0.1"
#: How long `new --installed-by*` waits for main's first pipeline, and how often it asks (#447).
PIPELINE_WAIT = int(os.environ.get("TRIAL_PIPELINE_WAIT", "1800"))
PIPELINE_POLL = float(os.environ.get("TRIAL_PIPELINE_POLL", "10"))
ROLE_LEVELS = {"automation": 30, "crew": 30, "triager": 20, "merger": 40}   # go-live.md step 1
BINDING_TEMPLATE = HERE / "legacy-binding.yaml.in"
FACTORY_YML = HERE.parent / "stand-factory" / "factory.yml.in"
JOURNAL = ".kcfactory/01-installed.md"
GIT_ID = ["-c", "user.name=Trial installer", "-c", "user.email=trial-installer@ee-trial.invalid",
          "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}"]


class Bundle:
    """An installer bundle unpacked into a folder: ``kirocrew-factory-<commit12>/`` with the tree,
    ``COMMIT`` and ``TAG`` (``tools/build_bundle.py``); or the same tree of a tag of the installer
    repository (:meth:`from_tag`, #447)."""

    def __init__(self, zip_path: Path, into: Path):
        if not zip_path.is_file() or not zipfile.is_zipfile(zip_path):
            raise Refused(f"{zip_path} is not an installer bundle (a zip)")
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            for n in names:
                parts = PurePosixPath(n).parts
                if n.startswith("/") or "\\" in n or ".." in parts or not parts:
                    raise Refused(f"{zip_path}: {n} is outside its folder")
            tops = {PurePosixPath(n).parts[0] for n in names}
            if len(tops) != 1:
                raise Refused(f"{zip_path} has {len(tops)} top folders, not one")
            zf.extractall(into)
        self._read(into / tops.pop(), str(zip_path), "not an installer bundle")

    @classmethod
    def from_tag(cls, src: Path, tag: str, into: Path) -> "Bundle":
        """The tree of *tag* in the installer checkout *src*, as its bundle holds it (``git archive``
        of the commit, with ``COMMIT`` and ``TAG``): no bundle file is needed (#447)."""
        def git(*args: str, **kw) -> subprocess.CompletedProcess:
            return subprocess.run(["git", "-C", str(src), *args], capture_output=True, timeout=600, check=False, **kw)

        r = git("rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{commit}}", text=True)
        if r.returncode:
            raise Refused(f"the installer checkout {src} has no tag {tag}: fetch it (git fetch origin tag {tag})")
        commit = r.stdout.strip()
        root = into / f"kirocrew-factory-{commit[:12]}"
        root.mkdir(parents=True)
        tree = git("archive", "--format=tar", commit)
        if tree.returncode:
            raise Refused(f"git archive {tag} failed: {tree.stderr.decode(errors='replace').strip()[-300:]}")
        x = subprocess.run(["tar", "-x", "-C", str(root)], input=tree.stdout, capture_output=True, timeout=600, check=False)
        if x.returncode:
            raise Refused(f"unpacking {tag} failed: {x.stderr.decode(errors='replace').strip()[-300:]}")
        (root / "COMMIT").write_text(commit + "\n", encoding="utf-8")
        (root / "TAG").write_text(tag + "\n", encoding="utf-8")
        self = cls.__new__(cls)
        self._read(root, f"{tag} of {src}", "not the installer at a release before the move")
        return self

    def _read(self, root: Path, what: str, why: str) -> None:
        self.root = root
        for need in ("tools/upgrade.py", "templates/ci.gitlab.yml", "templates/triage-prompt.md"):
            if not (self.root / need).is_file():
                raise Refused(f"{what} has no {need}: {why}")
        self.commit = _first_line(self.root / "COMMIT")
        self.tag = _first_line(self.root / "TAG")
        example = self.root / LEGACY / "factory.example.yml"
        m = re.search(r"(?m)^\s+models:\s*\[([^\]]*)\]", example.read_text(encoding="utf-8")) if example.is_file() else None
        self.models = [x.strip().strip("\"'") for x in m.group(1).split(",") if x.strip()] if m else []
        if len(self.models) != 2:
            raise Refused(f"{what}: {LEGACY}/factory.example.yml names no two review.models")

    def name(self) -> str:
        return self.tag or (self.commit[:12] if self.commit else self.root.name)


def _first_line(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip().splitlines()[0] if path.is_file() and path.read_text().strip() else ""


def render(text: str, values: dict[str, str]) -> str:
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", v)
    return text


def slug(model: str) -> str:
    """A model's job slug, as configure fills {{model_a_slug}}: lowercase, non-alphanumerics -> '-'."""
    return re.sub(r"[^a-z0-9]", "-", model.lower())


def add_include(text: str | None, entry: str) -> str:
    """.gitlab-ci.yml with a ``local:`` include of *entry*, as configure adds it."""
    if text is None:
        return f"include:\n  - local: {entry}\n"
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^include:\s*(#.*)?$", line):
            nxt = next((ln for ln in lines[i + 1:] if ln.strip() and not ln.lstrip().startswith("#")), "")
            indent = re.match(r"^(\s*)-", nxt).group(1) if re.match(r"^\s*-", nxt) else "  "
            lines.insert(i + 1, f"{indent}- local: {entry}")
            return "\n".join(lines) + "\n"
        if re.match(r"^include:", line):
            raise Refused(".gitlab-ci.yml has a one-line include: the factory's entry cannot be added to it")
    return text.rstrip("\n") + f"\n\ninclude:\n  - local: {entry}\n"


def add_stages(text: str, need: list[str]) -> str:
    """.gitlab-ci.yml with each stage of *need* in its ``stages:`` when it declares them, as a
    person's configure would (#447: Ka-Boo declares ``check`` and ``deploy`` only, so the
    factory's jobs with ``stage: test`` made GitLab refuse the pipeline). A file with no
    ``stages:`` keeps GitLab's own (build, test, deploy)."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^stages:\s*\[(.*)\]\s*(#.*)?$", line)
        if m:
            have = [x.strip().strip("\"'") for x in m.group(1).split(",") if x.strip()]
            add = [st for st in need if st not in have]
            if add:
                lines[i] = f"stages: [{', '.join(have + add)}]" + (f"  {m.group(2)}" if m.group(2) else "")
            return "\n".join(lines) + "\n"
        if re.match(r"^stages:\s*(#.*)?$", line):
            j, have, indent = i + 1, [], "  "
            while j < len(lines) and (re.match(r"^\s+-", lines[j]) or not lines[j].strip()):
                im = re.match(r"^(\s+)-\s*(.*?)\s*(#.*)?$", lines[j])
                if im:
                    indent = im.group(1)
                    have.append(im.group(2).strip("\"'"))
                    last = j
                j += 1
            if not have:
                raise Refused(".gitlab-ci.yml has a stages: with no list under it")
            for k, st in enumerate([st for st in need if st not in have]):
                lines.insert(last + 1 + k, f"{indent}- {st}")
            return "\n".join(lines) + "\n"
        if re.match(r"^stages:", line):
            raise Refused(f".gitlab-ci.yml has a stages: line this kit cannot read: {line.strip()}")
    return text


def legacy_tree(work: Path, pkg: Bundle, src: str, tag: str, v: dict[str, str]) -> None:
    """In the empty folder *work*: Ka-Boo's tag and docs/trial.md, then the factory as the bundle's
    release installs it, committed. Refused when that release installs .kcfactory/."""
    def git(*args: str) -> None:
        r = subprocess.run(["git", *GIT_ID, *args], cwd=work, capture_output=True, text=True, timeout=600, check=False)
        if r.returncode:
            raise Refused(f"git {args[0]} failed: {r.stderr.strip()[-300:]}")

    git("init", "-q")
    git("fetch", "-q", "--no-tags", str(src), f"refs/tags/{tag}")
    git("checkout", "-q", "-B", "main", "FETCH_HEAD")
    (work / "docs").mkdir(exist_ok=True)
    (work / "docs" / "trial.md").write_text(TRIAL_MD, encoding="utf-8")
    git("add", "docs/trial.md")
    git("commit", "-q", "-m", "docs/trial.md: the test issue's two lines")
    r = subprocess.run([sys.executable, "-I", str(pkg.root / "tools" / "upgrade.py"), str(work)], cwd=pkg.root,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=600, check=False)
    for line in (r.stdout + r.stderr).strip().splitlines()[-5:]:
        print(f"  upgrade.py: {line}", file=sys.stderr)
    if r.returncode:
        raise Refused(f"the bundle's tools/upgrade.py exited {r.returncode}")
    if (work / ".kcfactory" / "PACKAGE").exists() or not (work / LEGACY / "PACKAGE").is_file():
        raise Refused(f"the bundle ({pkg.name()}) installs .kcfactory/, not {LEGACY}/: --installed-by needs a "
                      f"release before the move")
    a, b = pkg.models
    models = {"model_a": a, "model_b": b, "model_a_slug": slug(a), "model_b_slug": slug(b)}
    t = pkg.root / "templates"
    (work / LEGACY / "ci.gitlab.yml").write_text(render((t / "ci.gitlab.yml").read_text(encoding="utf-8"), models))
    ci = work / ".gitlab-ci.yml"
    top = add_include(ci.read_text(encoding="utf-8") if ci.is_file() else None, f"{LEGACY}/ci.gitlab.yml")
    used = sorted(set(re.findall(r"(?m)^\s+stage:\s*([A-Za-z0-9_-]+)\s*$", (work / LEGACY / "ci.gitlab.yml").read_text())))
    ci.write_text(add_stages(top, used))
    rules = (f'glab api --hostname {v["host"]} "projects/{enc(v["project"])}/repository/files/factory.yml/raw?ref=main"')
    (work / LEGACY / "triage-prompt.md").write_text(render((t / "triage-prompt.md").read_text(encoding="utf-8"), {
        "cli": f"glab api --hostname {v['host']}", "forge": "GitLab", "project": v["project"], "read_rules": rules}))
    if (t / "review-calibration.md").is_file():
        (work / LEGACY / "review-calibration.md").write_text((t / "review-calibration.md").read_text(encoding="utf-8"))
    yml = render(FACTORY_YML.read_text(encoding="utf-8"), v)
    (work / "factory.yml").write_text(
        f"# Written by trial-repo.sh --installed-by {pkg.name()} (operation 3) from the stand's factory.yml.in.\n"
        + yml.rstrip("\n") + f"\n\nreview:\n  models: [{a}, {b}]\n  calibration: {LEGACY}/review-calibration.md\n")
    journal = work / JOURNAL
    journal.parent.mkdir(exist_ok=True)
    journal.write_text(f"# Installed\n\nThe factory of {pkg.name()} ({pkg.commit or 'no commit'}), installed into "
                       f"{LEGACY}/ by its tools/upgrade.py for {v['binding']}. The journal of a release before the "
                       f"move sits at the .kcfactory/ root.\n")
    git("add", "-A")
    git("commit", "-q", "-m", f"The factory of {pkg.name()}, installed by its tools/upgrade.py")


def _private_write(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    path.chmod(0o600)


def write_binding(run: Path, v: dict[str, str], person: str, roles: dict[str, tuple[str, str]]) -> Path:
    """<run>/also/binding/: ee-config.yaml from legacy-binding.yaml.in and its secrets.yaml (0600);
    each role's token also as an it#k1 needle, <run>/also/op3-<role>-token."""
    also = run / "also"
    d = also / "binding"
    for p in (run, also, d):
        p.mkdir(mode=0o700, exist_ok=True)
    also.chmod(0o700)
    d.chmod(0o700)
    _private_write(d / "secrets.yaml", f'operator: "{person}"\n' +
                   "".join(f'{role}: "{tok}"\n' for role, (tok, _login) in roles.items()))
    for role, (tok, _login) in roles.items():
        _private_write(also / f"op3-{role}-token", tok + "\n")
    cfg = d / "ee-config.yaml"
    _private_write(cfg, render(BINDING_TEMPLATE.read_text(encoding="utf-8"), v))
    return cfg


class GitLabRepo:
    def __init__(self, a, stand: Path):
        url = a.url or os.environ.get("GITLAB_URL", "")
        if not url:
            raise Refused("GITLAB_URL (or --url): the stand's GitLab address")
        self.url = url.rstrip("/")
        host = urllib.parse.urlparse(self.url).hostname or ""
        self.token = private_file(stand / f"{host}.seed-owner-token").strip()
        self.api = Api(a.api_base or f"{self.url}/api/v4", {"PRIVATE-TOKEN": self.token})
        settings = stand_settings(stand)
        self.group = settings.get("trial_group") or GROUP
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,200}", self.group) or ".." in self.group:
            raise Refused(f"trial_group of {stand / 'stand.yaml'} is not a group path: {self.group!r}")
        # A warning, not a refusal (the owner on !458): runs whose stand.yaml still names the
        # seed's group go on until a person changes that file.
        if a.what == "new" and self.group.split("/", 1)[0] == SEED_GROUP:
            print(f"trial-repo.sh: warning: trial_group {self.group} of stand.yaml: the seed's role tokens reach "
                  f"every project of {SEED_GROUP}; set trial_group: {GROUP} (docs/stand.md, \"The life-cycle "
                  f"trial's repositories\")", file=sys.stderr)
        named = "trial_group of stand.yaml" if settings.get("trial_group") else "stand.yaml names no trial_group"
        print(f"trial-repo.sh: group {self.group} ({named})", file=sys.stderr)
        self.id = a.id
        self.path = f"{self.group}/trial-{a.id}"
        self.git_base = os.environ.get("TRIAL_GIT_BASE") or self.url
        self.stand = stand

    def owner(self) -> str:
        return str((self.api.need("GET", "/user") or {}).get("username") or "")

    def project(self) -> dict | None:
        status, out = self.api.call("GET", f"/projects/{enc(self.path)}")
        if status == 404:
            return None
        if status != 200 or not isinstance(out, dict):
            raise Refused(f"GET the project {self.path}: HTTP {status}")
        return out if out.get("path_with_namespace") == self.path else None

    def ensure_absent(self) -> None:
        if self.project() is not None:
            raise Refused(f"{self.path} exists already: delete it first")

    def host(self) -> str:
        return urllib.parse.urlparse(self.url).hostname or ""

    def person_token(self) -> str:
        """The person's token: ``operator`` of ``<stand>/<host>/secrets.yaml`` (tester.md, "The token files")."""
        path = self.stand / self.host() / "secrets.yaml"
        token = flat_yaml(private_file(path)).get("operator", "")
        if not token:
            raise Refused(f"{path} has no operator")
        return token

    def clone_kaboo(self, run: Path, tag: str) -> str:
        """#442 item 2: no checkout named. Clone ``kaboo_project`` of ``stand.yaml`` (else
        KABOO_PROJECT) from the stand's GitLab with the person's token into ``<run>/kaboo-src`` and
        tag *tag* there: the clone's own tag when it has one, else the commit before the seed's
        first. Returns the checkout and prints which source it took."""
        project = stand_settings(self.stand).get("kaboo_project") or KABOO_PROJECT
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,200}", project) or ".." in project:
            raise Refused(f"kaboo_project of {self.stand / 'stand.yaml'} is not a project path: {project!r}")
        dest = Path(run) / "kaboo-src"
        env = _auth_env(PERSON, self.person_token())

        def git(*args: str, auth: bool = False) -> str:
            r = subprocess.run(["git", *args], env=env if auth else None,
                               capture_output=True, text=True, timeout=600, check=False)
            if r.returncode:
                raise Refused(f"git {args[0] if args[0] != '-C' else args[2]} of {project} failed: "
                              f"{r.stderr.strip()[-300:]}")
            return r.stdout.strip()
        if not (dest / ".git").is_dir():
            Path(run).mkdir(parents=True, exist_ok=True, mode=0o700)
            git("clone", "-q", "--no-checkout", f"{self.git_base}/{project}.git", str(dest), auth=True)
        if subprocess.run(["git", "-C", str(dest), "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          capture_output=True, check=False).returncode == 0:
            how = f"its tag {tag}"
        else:
            seeds = git("-C", str(dest), "log", "--all", "--reverse", "--format=%H", "--fixed-strings",
                        f"--grep={SEED_TITLE}").split()
            if not seeds:
                raise Refused(f"{project} has neither the tag {tag} nor a seed commit: pass --kaboo-src")
            before = git("-C", str(dest), "rev-parse", f"{seeds[0]}^1")
            git("-C", str(dest), "tag", tag, before)
            how = f"the commit before the seed, {before[:7]}, tagged {tag} there"
        print(f"trial-repo.sh: Ka-Boo source {project} of the stand's GitLab, cloned into {dest} ({how})",
              file=sys.stderr)
        return str(dest)

    def role_tokens(self, pid: int) -> dict[str, tuple[str, str]]:
        """{role: (token, bot login)}: one project access token per role, at go-live.md's level."""
        expires = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()
        out = {}
        for role, level in ROLE_LEVELS.items():
            t = self.api.need("POST", f"/projects/{pid}/access_tokens", {
                "name": f"trial-{role}", "scopes": ["api", "read_repository", "write_repository"],
                "access_level": level, "expires_at": expires}) or {}
            user = self.api.need("GET", f"/users/{int(t.get('user_id') or 0)}") or {}
            if not t.get("token") or not user.get("username"):
                raise Refused(f"the project access token of the {role} came back without its token or account")
            out[role] = (str(t["token"]), str(user["username"]))
        return out

    def new(self, mode: str, src: str, tag: str, legacy: dict | None = None) -> None:
        status, group = self.api.call("GET", f"/groups/{enc(self.group)}")
        if status == 404:
            raise Refused(f"the stand has no group {self.group}: set trial_group in stand.yaml to the stand's "
                          f"group (GET /groups/{self.group}: HTTP 404)")
        if status != 200 or not isinstance(group, dict):
            raise Refused(f"GET /groups/{self.group}: HTTP {status}")
        users = self.api.need("GET", f"/users?username={PERSON}") or []
        person = next((u for u in users if u.get("username") == PERSON), None)
        if person is None:
            raise Refused(f"no account {PERSON} on the stand (stand-seed.sh makes it)")
        proj = self.api.need("POST", "/projects", {
            "name": self.path.rsplit("/", 1)[1], "path": self.path.rsplit("/", 1)[1], "namespace_id": group["id"],
            "visibility": "private", "initialize_with_readme": mode == "empty", "default_branch": "main",
            "auto_devops_enabled": False, "description": MARKER.format(id=self.id)})
        pid = proj["id"]
        self.api.need("POST", f"/projects/{pid}/members", {"user_id": person["id"], "access_level": MAINTAINER})
        if legacy is not None:
            self.new_legacy(pid, src, tag, legacy)
        else:
            if mode == "kaboo":
                push(src, tag, f"{self.git_base}/{self.path}.git", self.owner(), self.token)
                self.api.need("PUT", f"/projects/{pid}", {"default_branch": "main"})
                self.api.need("POST", f"/projects/{pid}/repository/commits", {
                    "branch": "main", "commit_message": "docs/trial.md: the test issue's two lines",
                    "actions": [{"action": "create", "file_path": "docs/trial.md", "content": TRIAL_MD}]})
        runners = self.api.need("GET", f"/projects/{pid}/runners?per_page=100") or []
        if not any(r.get("status") == "online" or r.get("online") is True for r in runners):
            raise Refused(f"no runner is online for {self.path}: its pipelines would never run "
                          f"(the project stays, listed in made.jsonl; trial-repo.sh delete --forge gitlab "
                          f"--id {self.path.rsplit('trial-', 1)[1]} removes it)")

    def new_legacy(self, pid: int, src: str, tag: str, legacy: dict) -> None:
        """Operation 3's starting point: Ka-Boo and the test's doc, the factory as the bundle's
        release installs it (its upgrade.py, into factory/), pushed as main; the role accounts;
        main protected as go-live.md step 4; and the binding the tester applies."""
        pkg: Bundle = legacy["bundle"]
        roles = self.role_tokens(pid)
        name = self.path.rsplit("/", 1)[1]
        values = {"url": self.url, "host": self.host(), "project": self.path, "binding": name,
                  "crew_bots": roles["crew"][1], "triager_bots": roles["triager"][1]}
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "repo"
            work.mkdir()
            legacy_tree(work, pkg, src, tag, values)
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True,
                                 timeout=60, check=True).stdout.strip()
            push_head(work, f"{self.git_base}/{self.path}.git", self.owner(), self.token)
        self.api.need("PUT", f"/projects/{pid}", {"default_branch": "main"})
        self.wait_green(pid, sha)
        self.api.call("DELETE", f"/projects/{pid}/protected_branches/main")
        self.api.need("POST", f"/projects/{pid}/protected_branches",
                      {"name": "main", "push_access_level": 0, "merge_access_level": MAINTAINER})
        legacy["config"] = write_binding(legacy["run"], values, legacy["person"], roles)

    def wait_green(self, pid: int, sha: str) -> None:
        """Wait for main's first pipeline, of *sha*; refuse with one line when it is not green
        (#447: the factory rightly refuses to work on a red default branch)."""
        deadline = time.monotonic() + PIPELINE_WAIT
        name = self.path.rsplit("trial-", 1)[1]
        left = (f"the project stays, listed in made.jsonl; trial-repo.sh delete --forge gitlab --id {name} "
                f"removes it")
        while True:
            q = urllib.parse.urlencode({"ref": "main", "sha": sha, "per_page": 5})
            got = self.api.need("GET", f"/projects/{pid}/pipelines?{q}") or []
            p = next((x for x in got if isinstance(x, dict) and x.get("sha") == sha), None)
            status = str((p or {}).get("status") or "")
            if status == "success":
                print(f"trial-repo.sh: main's first pipeline is green ({sha[:12]})", file=sys.stderr)
                return
            if status in ("failed", "canceled", "skipped"):
                raise Refused(f"main's first pipeline is {status} ({(p or {}).get('web_url') or sha[:12]}): the "
                              f"factory refuses a red default branch, so the trial cannot start ({left})")
            if time.monotonic() >= deadline:
                raise Refused(f"main's first pipeline of {sha[:12]} is {status or 'not there'} after "
                              f"{PIPELINE_WAIT} s ({left})")
            time.sleep(PIPELINE_POLL)

    def scheduled(self) -> dict | None:
        """This run's project after an earlier delete only marked it: GitLab renamed it
        ``trial-<id>-deletion_scheduled-<project id>``, so its old path answers 404."""
        name = self.path.rsplit("/", 1)[1]
        q = urllib.parse.urlencode({"search": name, "per_page": 100})
        status, out = self.api.call("GET", f"/groups/{enc(self.group)}/projects?{q}")
        if status != 200 or not isinstance(out, list):
            raise Refused(f"GET the projects of {self.group}: HTTP {status}")
        mark = re.compile(rf"{re.escape(self.path)}-deletion_scheduled-(\d+)\Z")
        for p in out:
            m = mark.match(str(p.get("path_with_namespace") or ""))
            if m and int(m.group(1)) == p.get("id"):
                return p
        return None

    def delete(self) -> str:
        proj = self.project()
        if proj is None:
            # An earlier delete that only marked it, then stopped: go on from there.
            proj = self.scheduled()
            if proj is None:
                return f"{self.path}: gone already"
        pid = proj["id"]
        if proj is not None and proj.get("path_with_namespace") == self.path:
            self.api.need("DELETE", f"/projects/{pid}")
        # Marked for deletion only (delayed deletion): GitLab renames such a project
        # (`...-deletion_scheduled-<id>`), so it is read again by its id and removed for good
        # under the path it has now.
        again = self.by_id(pid)
        if again is not None:
            q = urllib.parse.urlencode({"permanently_remove": "true", "full_path": again["path_with_namespace"]})
            self.api.need("DELETE", f"/projects/{pid}?{q}")
        for _ in range(10):
            if self.by_id(pid) is None:
                return f"{self.path}: deleted"
            time.sleep(1)
        raise Refused(f"{self.path} (project {pid}) still answers after its deletion")

    def by_id(self, pid: int) -> dict | None:
        status, out = self.api.call("GET", f"/projects/{pid}")
        if status == 404:
            return None
        if status != 200 or not isinstance(out, dict):
            raise Refused(f"GET the project {pid}: HTTP {status}")
        return out


class GitHubRepo:
    def __init__(self, a, stand: Path):
        gh = flat_yaml(private_file(stand / "github.yaml"))
        self.login, self.token = gh.get("login", ""), gh.get("token", "")
        if not self.login or not self.token:
            raise Refused(f"{stand / 'github.yaml'} needs login and token")
        self.api = Api(a.api_base or GITHUB_API, {"Authorization": f"Bearer {self.token}",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
        self.id = a.id
        self.path = f"{self.login}/trial-{a.id}"
        self.git_base = os.environ.get("TRIAL_GIT_BASE") or GITHUB_GIT

    def exists(self) -> bool:
        status, out = self.api.call("GET", f"/repos/{self.path}")
        if status == 404:
            return False
        if status != 200:
            raise Refused(f"GET the repository {self.path}: HTTP {status}")
        return (out or {}).get("full_name") == self.path

    def ensure_absent(self) -> None:
        # POST /user/repos makes the repository under the token's own account: a token of another
        # account would make one this tool never lists or deletes.
        who = str((self.api.need("GET", "/user") or {}).get("login") or "")
        if who != self.login:
            raise Refused(f"the token of github.yaml is {who or 'no one'}'s, not {self.login}'s")
        if self.exists():
            raise Refused(f"{self.path} exists already: delete it first")

    def new(self, mode: str, src: str, tag: str) -> None:
        self.api.need("POST", "/user/repos", {"name": self.path.split("/", 1)[1], "private": True,
                                              "auto_init": mode == "empty", "has_wiki": False,
                                              "description": MARKER.format(id=self.id)})
        if mode == "kaboo":
            push(src, tag, f"{self.git_base}/{self.path}.git", self.login, self.token)
            self.api.need("PATCH", f"/repos/{self.path}", {"default_branch": "main"})
            self.api.need("PUT", f"/repos/{self.path}/contents/docs/trial.md", {
                "message": "docs/trial.md: the test issue's two lines", "branch": "main",
                "content": base64.b64encode(TRIAL_MD.encode()).decode()})

    def delete(self) -> str:
        if not self.exists():
            return f"{self.path}: gone already"
        self.api.need("DELETE", f"/repos/{self.path}")
        if self.exists():
            raise Refused(f"{self.path} still answers after its deletion")
        return f"{self.path}: deleted"


# ---------------------------------------------------------------- the command

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="trial-repo.sh", description=__doc__.splitlines()[0])
    p.add_argument("what", choices=["new", "delete"])
    p.add_argument("--forge", required=True, choices=["gitlab", "github"])
    p.add_argument("--mode", choices=["empty", "kaboo"])
    p.add_argument("--id", required=True, help="the trial id: the repository is trial-<id>")
    p.add_argument("--kaboo-src", default=os.environ.get("KABOO_SRC", ""))
    p.add_argument("--run", default=os.environ.get("TRIAL_RUN", ""))
    p.add_argument("--url", default="", help="the stand's GitLab (default GITLAB_URL)")
    p.add_argument("--api-base", default="", help=argparse.SUPPRESS)
    p.add_argument("--installed-by", default="", metavar="BUNDLE",
                   help="operation 3: the factory as this installer bundle's release installs it, and its binding")
    p.add_argument("--installed-by-tag", nargs="?", const=LEGACY_TAG, default="", metavar="TAG",
                   help=f"operation 3 with no bundle file: the tree of TAG (default {LEGACY_TAG}) of the installer "
                        "checkout (--installer-src), as its bundle would hold it")
    p.add_argument("--installer-src", default="", metavar="DIR",
                   help="the installer checkout --installed-by-tag reads (default: the one this kit is in)")
    a = p.parse_args(argv)
    if not ID.match(a.id):
        p.error("--id: letters, digits, '.', '_' or '-', at most 61")
    stand = Path(os.environ.get("TRIAL_STAND") or Path.home() / "issue-radar-ee-stand")
    with tempfile.TemporaryDirectory() as tmp:
        return _main(p, a, stand, Path(tmp))


def installer_src(given: str) -> Path:
    """The installer checkout --installed-by-tag reads: *given*, else the one this kit is in."""
    if given:
        return Path(given).expanduser().resolve()
    r = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                       timeout=60, check=False)
    if r.returncode or not r.stdout.strip():
        raise Refused(f"{HERE} is not in a git checkout of the installer: name one with --installer-src")
    return Path(r.stdout.strip())


def _main(p: argparse.ArgumentParser, a: argparse.Namespace, stand: Path, tmp: Path) -> int:
    try:
        if a.installed_by and a.installed_by_tag:
            raise Refused("--installed-by and --installed-by-tag: name the release once, a bundle or a tag")
        if a.installer_src and not a.installed_by_tag:
            raise Refused("--installer-src goes with --installed-by-tag")
        if a.installed_by or a.installed_by_tag:
            if a.what != "new":
                raise Refused("--installed-by is for new")
            if a.forge != "gitlab":
                raise Refused("--installed-by is GitLab only: on GitHub the role accounts are Apps the App pass "
                              "makes, not tokens a config can name")
            if a.mode != "kaboo":
                raise Refused("--installed-by needs --mode kaboo: the move needs a default branch whose pipeline "
                              "is green, and Ka-Boo brings its CI")
        repo = (GitLabRepo if a.forge == "gitlab" else GitHubRepo)(a, stand)
        if a.what == "delete":
            print(repo.delete())
            return 0
        if not a.mode:
            p.error("new needs --mode empty|kaboo")
        if not a.run:
            p.error("new needs --run or TRIAL_RUN (made.jsonl)")
        tag = ""
        if a.mode == "kaboo":
            # #303: a stand.yaml without kaboo_tag takes the kit's own tag; the line says which.
            named = stand_settings(stand).get("kaboo_tag", "")
            tag = named or KABOO_TAG
            print(f"trial-repo.sh: Ka-Boo tag {tag} ({'kaboo_tag of ' + str(stand / 'stand.yaml') if named else 'the kit default'})",
                  file=sys.stderr)
            if not a.kaboo_src and stand_settings(stand).get("kaboo_src"):
                a.kaboo_src = str(Path(stand_settings(stand)["kaboo_src"]).expanduser())
                print(f"trial-repo.sh: Ka-Boo source {a.kaboo_src} (kaboo_src of stand.yaml)", file=sys.stderr)
            elif a.kaboo_src:
                print(f"trial-repo.sh: Ka-Boo source {a.kaboo_src} (--kaboo-src or KABOO_SRC)", file=sys.stderr)
            elif a.forge == "gitlab":
                a.kaboo_src = repo.clone_kaboo(Path(a.run), tag)
            else:
                raise Refused("--kaboo-src (or KABOO_SRC, or kaboo_src of stand.yaml): a checkout of Ka-Boo")
        legacy = None
        if a.installed_by or a.installed_by_tag:
            # Read before anything is made: a bundle or a person's token that is not right makes nothing.
            if a.installed_by_tag:
                pkg = Bundle.from_tag(installer_src(a.installer_src), a.installed_by_tag, tmp)
            else:
                pkg = Bundle(Path(a.installed_by).expanduser().resolve(), tmp)
            legacy = {"bundle": pkg, "person": repo.person_token(), "run": Path(a.run)}
        # One that is there already is not this run's: it is never written down (trial-clean.sh
        # would delete it). Written before it is made, once, so a failed run leaves it listed.
        repo.ensure_absent()
        # #447: a line trial-clean.sh removed already is not this repository's: one made again
        # under the same id gets a line of its own, after the one its clean covers, so it is deleted too.
        done = made.cleaned(Path(a.run))
        if not any(r.get("kind") == "repository" and r.get("forge") == a.forge and r.get("id") == repo.path
                   and made.is_open(i, r, done) for i, r in enumerate(made.read(Path(a.run)))):
            made.add(Path(a.run), "repository", repo.path, a.forge, by="trial-repo.sh")
        if legacy is not None:
            repo.new(a.mode, a.kaboo_src, tag, legacy)
        else:
            repo.new(a.mode, a.kaboo_src, tag)
        print(repo.path)
        if legacy is not None:
            print(f"binding: {legacy['config']}")
        return 0
    except Refused as e:
        print(f"trial-repo.sh: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

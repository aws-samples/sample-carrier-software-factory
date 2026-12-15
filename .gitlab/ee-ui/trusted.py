"""Files the default branch's ee-ui job keeps for merge requests, in the generic package registry.

ee-ui keeps two things there (#133):

- ``ee-ui-kc``: the git objects of the Kiro Crew checkout port-tests.sh runs in (the CORE and
  UPSTREAM commits, website/ and src/kiro_crew/ only), so a merge request does not fetch the same
  two commits from GitHub every time. Only ``objects/`` and ``shallow`` are kept: the job writes
  the config, the hooks and the sparse checkout itself. Version: the two commits.
- ``ee-ui-tsc``: the typecheck's incremental state after the default branch's full check, so a
  merge request's first pipeline checks only what it changes. Version: the default branch.

A merge request's job token can upload to the registry too, and a forged state would hide type
errors, so a file is used only when all of these hold:

- its name carries the id of the pipeline that uploaded it (``state-<id>.json.gz``), and that
  file's own upload record is that pipeline, a ``push`` pipeline of the default branch's name;
- that pipeline was started by a person in ``humans`` or by the ``merger`` account of the default
  branch's own factory.yml (the registry records who started it). A pipeline of a tag named like the default branch, on a
  commit of the branch, given pipeline variables, records the same ref, source and commit as a
  push; who started it is what pipeline variables cannot change. The default branch is changed
  by merges, and a merge's pipeline is started by whoever merged (a person, or the merger);
- that pipeline's commit is in the default branch's history (``refs/heads/<branch>``, fetched
  here), so a tag named like the branch, off the branch, does not pass;
- no newer file of the version has the same name (an upload over it would be what the registry
  serves), and the bytes read have the sha256 the registry recorded for it.

Anything else is no file, and the job works as without it: a full typecheck, a fetch from GitHub.

The test map is kept and read the same way (#136): ``test-map`` uploads ``map-<id>.json.gz``
with ``put``, and the merge requests' test selection and ``test-map`` itself read it through
:func:`newest`. A map that does not pass is no map, and every test runs.

#720: a feature branch (``feature/*``) keeps a test map of its own, read and written the same way
with that branch in place of the default branch: a push pipeline of the feature branch, its
history, its version. Who may start that pipeline is still read from the DEFAULT branch's
factory.yml (``humans`` and ``merger``). The feature branch is not protected, so code pushed
straight to it is mapped by the next such pipeline; the owner accepted that (#720): its merge
request into the default branch needs a person's approval and both reviews, and selects with the
default branch's map.

    python3 trusted.py get <package> <version> <stem> <out>    exit 0: written; 3: none trusted
    python3 trusted.py has <package> <version> <stem> <out>    exit 0: one is there; 3: none (no download)
    python3 trusted.py put <package> <version> <stem> <file>   on a push to the default branch only
    (the test map of a feature branch: update.sh calls put() with a Registry of that branch, #720)

<stem> is the file's name before the pipeline id; the suffix is that of <out> or <file>. ``get``
and ``has`` exit 3 on anything unexpected, ``put`` exits 0: the caller goes on without the file.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

MAX_BYTES = 512 * 1024 * 1024
#: How far back in the default branch an uploading pipeline's commit may be.
HISTORY = 500
#: The bare repository holding the default branch's history, fetched once per job
#: (:meth:`Registry.on_branch`). A container's /tmp lives as long as its job.
TIP_DIR = os.environ.get("EE_UI_TRUSTED_TIP") or "/tmp/ee-ui-trusted-tip"


def _tip_ref(branch: str) -> str:
    """Where :data:`TIP_DIR` keeps *branch*'s history: one ref per branch (#720)."""
    return f"refs/heads/tip-{version_of(branch)}"


def _has_tip(branch: str) -> bool:
    return subprocess.run(["git", "-C", TIP_DIR, "rev-parse", "-q", "--verify", _tip_ref(branch)],
                          capture_output=True, timeout=30).returncode == 0


def version_of(text: str) -> str:
    """A version the registry takes: `beta/v0.2` -> `beta-v0.2` (as the test map's)."""
    return re.sub(r"[^A-Za-z0-9.-]", "-", text).strip(".-") or "default"


def file_name(stem: str, pipeline: int | str, suffix: str) -> str:
    return f"{stem}-{pipeline}{suffix}"


def candidates(files: list[dict], stem: str, suffix: str, branch: str,
               people: set[str] | None = None) -> list[tuple[dict, str]]:
    """``(file, commit)`` of *files* (the registry's package files, newest first) that a push
    pipeline of *branch* uploaded under its own id, started by one of *people*, and that no newer
    file shadows by name."""
    name = re.compile(re.escape(stem) + r"-(\d+)" + re.escape(suffix) + r"\Z")
    seen: set[str] = set()
    out = []
    for f in files:
        fname = str(f.get("file_name") or "")
        shadowed = fname in seen
        seen.add(fname)
        m = name.match(fname)
        if shadowed or not m:
            continue
        for p in f.get("pipelines") or []:
            who = str((p.get("user") or {}).get("username") or "")
            if (str(p.get("id")) == m[1] and p.get("ref") == branch and p.get("source") == "push"
                    and re.fullmatch(r"[0-9a-f]{40}", str(p.get("sha") or ""))
                    and people is not None and who in people):
                out.append((f, p["sha"]))
                break
    return out


def _logins(factory_yml: str, key: str) -> set[str] | None:
    """The logins of the one-line ``key: [a, b]``; empty without the key; None: another form,
    or the key more than once."""
    found = re.findall(rf"(?m)^[\"']?{key}[\"']?\s*:(.*)$", factory_yml)
    if not found:
        return set()
    m = re.match(r"\s*\[([^\]\n]*)\]", found[0]) if len(found) == 1 else None
    if not m:
        return None
    return {y for x in m[1].split(",") if (y := x.strip().strip("'\"").strip())}


def people_of(factory_yml: str) -> set[str]:
    """The logins of ``humans: [a, b]`` and ``merger: [c]`` in a factory.yml (their one-line
    form; anything else: none): who may start a pipeline whose uploads count. A ``merger``
    login that is also in ``crew`` or ``triager`` does not count: those tokens act on what an
    issue or merge request says, and could push a tag named like the branch. When ``crew`` or
    ``triager`` is in another form, no ``merger`` login counts."""
    crew, triager = _logins(factory_yml, "crew"), _logins(factory_yml, "triager")
    merger = _logins(factory_yml, "merger") or set()
    if crew is None or triager is None:
        merger = set()
    return (_logins(factory_yml, "humans") or set()) | (merger - (crew or set()) - (triager or set()))


#: The feature branches that keep a test map of their own (#720): factory.yml's ``designs:
#: branches`` (tests/test_test_select.py holds the two equal).
FEATURE_BRANCHES = "feature/*"


def is_feature(branch: str | None, default: str | None) -> bool:
    import fnmatch
    return bool(branch) and branch != default and fnmatch.fnmatchcase(branch, FEATURE_BRANCHES)


class Registry:
    """The project's generic packages through the job token. *branch*: the branch whose files
    count (whose push pipelines uploaded them, in whose history their commit is), the default
    branch unless a feature branch is named (#720)."""

    def __init__(self, env: dict | None = None, branch: str | None = None):
        env = os.environ if env is None else env
        self.api, self.project, self.token = (env.get(k) for k in ("CI_API_V4_URL", "CI_PROJECT_ID", "CI_JOB_TOKEN"))
        self.default, self.pipeline = env.get("CI_DEFAULT_BRANCH"), env.get("CI_PIPELINE_ID")
        if branch and branch != self.default and not is_feature(branch, self.default):
            raise RuntimeError(f"{branch} is neither the default branch nor a feature branch")
        self.branch = branch or self.default
        self.repo = env.get("CI_PROJECT_DIR") or "."
        if not (self.api and self.project and self.token and self.default):
            raise RuntimeError("no job token or default branch")
        self.base = f"{self.api}/projects/{self.project}/packages"

    def call(self, url: str, data: bytes | None = None, method: str = "GET") -> bytes:
        if not url.startswith("https://"):  # the job token never goes over plain HTTP (#623)
            raise RuntimeError("the registry address is not https://, so the job token is not sent")
        req = urllib.request.Request(url, data=data, method=method, headers={"JOB-TOKEN": self.token})
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.read(MAX_BYTES + 1)

    def files(self, package: str, version: str) -> list[dict]:
        q = urllib.parse.urlencode({"package_type": "generic", "package_name": package, "package_version": version,
                                    "order_by": "created_at", "sort": "desc", "per_page": 100})
        pkgs = json.loads(self.call(f"{self.base}?{q}"))
        pkg = next((p for p in pkgs if p.get("name") == package and p.get("version") == version), None)
        if pkg is None:
            return []
        return json.loads(self.call(f"{self.base}/{pkg['id']}/package_files?order_by=created_at&sort=desc&per_page=100"))

    def on_branch(self, sha: str) -> bool:
        """Whether *sha* is in the last :data:`HISTORY` commits of :attr:`branch`, the branch
        and not a tag of its name (``refs/heads/``). The branch is fetched once per job into a
        bare repository of its own (:data:`TIP_DIR`), so the job's checkout is not changed. The
        origin's address carries the job token: no error from here names it."""
        self._tip(self.branch)
        try:
            # No lazy fetch here: a commit the history lacks is not on the branch.
            r = subprocess.run(["git", "-C", TIP_DIR, "-c", "remote.origin.promisor=false", "merge-base", "--is-ancestor",
                                sha, _tip_ref(self.branch)], capture_output=True, timeout=60)
        except (subprocess.SubprocessError, OSError) as e:
            raise RuntimeError(f"cannot read {self.branch} from origin ({type(e).__name__})") from None
        return r.returncode == 0

    def _tip(self, branch: str) -> None:
        """Fetch *branch*'s last :data:`HISTORY` commits, once per job and branch."""
        try:
            if _has_tip(branch):
                return
            git = ["git", "-C", TIP_DIR, "-c", "gc.auto=0"]
            if subprocess.run([*git, "remote", "get-url", "origin"], capture_output=True, timeout=30).returncode != 0:
                url = subprocess.run(["git", "-C", self.repo, "remote", "get-url", "origin"], check=True,
                                     capture_output=True, text=True, timeout=30).stdout.strip()
                subprocess.run(["rm", "-rf", TIP_DIR], check=True, capture_output=True, timeout=30)
                subprocess.run(["git", "init", "-q", "--bare", TIP_DIR], check=True, capture_output=True, timeout=30)
                # A partial clone: people() reads one blob, factory.yml, which git then fetches alone.
                for args in (["remote", "add", "origin", url], ["config", "remote.origin.promisor", "true"],
                             ["config", "remote.origin.partialclonefilter", "blob:none"]):
                    subprocess.run([*git, *args], check=True, capture_output=True, timeout=120)
            subprocess.run([*git, "fetch", "-q", "--no-tags", "--filter=blob:none", f"--depth={HISTORY}", "origin",
                            f"+refs/heads/{branch}:{_tip_ref(branch)}"], check=True, capture_output=True, timeout=120)
        except (subprocess.SubprocessError, OSError) as e:
            raise RuntimeError(f"cannot read {branch} from origin ({type(e).__name__})") from None

    def people(self) -> set[str]:
        """``humans`` and ``merger`` of the default branch's factory.yml (not the merge request's):
        who may start a pipeline whose uploads count. Pipeline variables cannot change who that was."""
        self._tip(self.default)
        try:
            r = subprocess.run(["git", "-C", TIP_DIR, "show", f"{_tip_ref(self.default)}:factory.yml"],
                               capture_output=True, text=True, timeout=60)
        except (subprocess.SubprocessError, OSError, UnicodeDecodeError) as e:
            raise RuntimeError(f"cannot read factory.yml of {self.default} ({type(e).__name__})") from None
        return people_of(r.stdout) if r.returncode == 0 else set()

    def download(self, package: str, version: str, f: dict) -> bytes:
        body = self.call(f"{self.base}/generic/{package}/{version}/{urllib.parse.quote(f['file_name'])}")
        if len(body) > MAX_BYTES or hashlib.sha256(body).hexdigest() != f.get("file_sha256"):
            who = "the default branch" if self.branch == self.default else self.branch
            raise RuntimeError(f"{f['file_name']} is not the file {who} uploaded")
        return body

    def upload(self, package: str, version: str, name: str, body: bytes) -> None:
        self.call(f"{self.base}/generic/{package}/{version}/{urllib.parse.quote(name)}", data=body, method="PUT")


def split(path: str, stem: str) -> str:
    """The suffix *path* ends with after its stem (`state.json.gz` -> `.json.gz`)."""
    base = os.path.basename(path)
    return base[len(stem):] if base.startswith(stem) else os.path.splitext(base)[1]


def newest(reg: Registry, package: str, version: str, stem: str, suffix: str) -> tuple[dict, str] | None:
    """``(file, commit)`` of the newest file of *package* *version* that passes every check of the
    module docstring; None: none does. The test map (#136) is read this way too
    (`.gitlab/test-select/selection.py`, `fetch_map`; `map_update.py`, `fetch_trusted`)."""
    rows = reg.files(package, version)
    found = candidates(rows, stem, suffix, reg.branch, reg.people()) if rows else []
    return next(((f, sha) for f, sha in found if reg.on_branch(sha)), None)


def get(reg: Registry, package: str, version: str, stem: str, out: str, fetch: bool = True) -> int:
    trusted = newest(reg, package, version, stem, split(out, stem))
    if trusted is None:
        print(f"trusted: no {package} {version} from a pipeline of {reg.branch}")
        return 3
    f, sha = trusted
    if not fetch:
        print(f"trusted: {package} {version} has {f['file_name']} (at {sha[:8]})")
        return 0
    body = reg.download(package, version, f)
    with open(out, "wb") as fh:
        fh.write(body)
    print(f"trusted: {package} {version} {f['file_name']} at {sha[:8]} ({len(body)} bytes)")
    return 0


def put(reg: Registry, package: str, version: str, stem: str, path: str, env: dict | None = None) -> int:
    env = os.environ if env is None else env
    if (env.get("CI_COMMIT_BRANCH") != reg.branch or env.get("CI_PIPELINE_SOURCE") != "push"
            or env.get("CI_COMMIT_TAG")):
        print(f"trusted: not a push to {reg.branch}: nothing uploaded")
        return 0
    with open(path, "rb") as fh:
        body = fh.read()
    name = file_name(stem, reg.pipeline, split(path, stem))
    reg.upload(package, version, name, body)
    print(f"trusted: uploaded {package} {version} {name} ({len(body)} bytes)")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 5 or argv[0] not in ("get", "has", "put"):
        print("\n".join(x for x in __doc__.splitlines() if x.startswith("    python3")), file=sys.stderr)
        return 2
    op, package, version, stem, path = argv
    try:
        reg = Registry()
        if op == "put":
            return put(reg, package, version_of(version), stem, path)
        return get(reg, package, version_of(version), stem, path, fetch=op == "get")
    except Exception as e:  # noqa: BLE001 - any failure here only costs the job the faster path
        print(f"trusted: {op} {package}: {type(e).__name__}: {e}")
        return 0 if op == "put" else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

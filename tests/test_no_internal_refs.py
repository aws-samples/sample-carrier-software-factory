"""The bundle is for external users: what it ships names no internal tools or hosts,
and says one licence, Apache-2.0 (#264).

The files are the ones tools/build_bundle.py puts in: the installer's tracked tree
and EE's docs/modules/*.md at ee.lock's commit (ee-docs/). The ee-docs part needs
an Issue Radar EE checkout with that commit: set EE_REPO to run it.

#697: the tool-word check reads every tracked text file, Issue Radar EE's tree and the
recorded replay states included. It stays out of three files only: this one (it holds the
patterns), EE's own guard (the same), and ``factory.yml`` (the running factory's configuration,
which names the home forge's host on purpose); and out of EE's built interface,
``apps/issue-radar-ee/app/issue-radar-ee/ui/dist/``, which carries Kiro Crew's own interface
strings, as EE's guard says.

What these checks cannot see: pictures (no text to read), the git history and commit authors,
and the repository's page on GitHub (its description, topics and releases). A name this tree may
not hold, such as a person's first and last name, cannot be written here either, since this
file would then name it: the bridge's own check before a sync to GitHub is the place for those.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from harness import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_bundle  # noqa: E402
import ee_pin  # noqa: E402

# #664: `w.amazon.com` is an internal wiki host. The lookbehind keeps it from matching
# inside the public `www.amazon.com`, which Kiro Crew's reproduced NOTICE names.
# #697: the audit found `amazon-internal`, "dev desktop", `dev-dsk` and the stand's CloudFront
# hosts past the first list; `phonetool`, `sim.amazon`, `t.corp.` and `quip` it named too.
# `\bquip\b` does not match inside "équipe".
BANNED = re.compile(
    r"toolbox|midway auth|\bmwinit\b|aws\.dev|corp\.amazon|code\.amazon\.com|(?<!\w)w\.amazon\.com|a2z\.com"
    r"|\bisengard\b|\bbrazil\b|\bkcws"
    r"|amazon-internal|dev[ -]desktop|dev-dsk|phonetool|sim\.amazon|\bt\.corp\.|\bquip\b",
    re.IGNORECASE,
)
# Case-sensitive: "midway" and "guardian" in lower case are English words ("restart midway").
# A ticket number of the form the audit names: `D` and eight to ten digits.
BANNED_CASE = re.compile(r"\bMidway\b|\bGuardian\b|\bD[0-9]{8,10}\b")
# A CloudFront host with a distribution id may be a real distribution (the stand's own). The one
# allowed is the example of AWS's CloudFront documentation, which a reader knows as a sample.
# `<id>.cloudfront.net` and the bare `cloudfront.net` do not match.
CLOUDFRONT = re.compile(r"\b[a-z0-9]{13,14}\.cloudfront\.net\b")
CLOUDFRONT_EXAMPLE = "d111111abcdef8.cloudfront.net"
SELF = "tests/test_no_internal_refs.py"  # holds the patterns themselves
# Issue Radar EE's own tree, imported with its history; its shipped files have their own
# guard as well. Not shipped: tools/build_bundle.py leaves it out (NOT_SHIPPED; not
# export-ignore, which would empty EE's own release build), and
# test_the_bundle_tree_ships_no_own_files_and_no_internal_names checks what the bundle takes.
EE_TREE = "apps/issue-radar-ee/"
EE_GUARD = EE_TREE + "tests/install/test_no_internal_refs.py"  # holds its own patterns
# EE's built interface: Kiro Crew's own interface strings, as EE's guard says (#697).
EE_DIST = EE_TREE + "app/issue-radar-ee/ui/dist/"
# This repository's own factory rules: forge.url must be the forge this repository lives on.
# Not shipped: .gitattributes marks it export-ignore, so `git archive` (the bundle) leaves it out.
OWN_RULES = "factory.yml"


def banned(line: str) -> bool:
    """Whether *line* names an internal tool, host or ticket (#264, #697)."""
    return bool(BANNED.search(line) or BANNED_CASE.search(line)
                or any(m.group(0) != CLOUDFRONT_EXAMPLE for m in CLOUDFRONT.finditer(line)))


def _hits(files: list[tuple[str, bytes]]) -> list[str]:
    out = []
    for path, content in files:
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            continue
        out += [f"{path}:{n}: {ln.strip()[:120]}" for n, ln in enumerate(text.splitlines(), 1) if banned(ln)]
    return out


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_installer_tree_names_no_internal_tools_or_hosts() -> None:
    """#697: every tracked text file, EE's tree and the replay states included, but for the
    three files that hold patterns or the home forge on purpose and EE's built interface."""
    tracked = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], check=True, capture_output=True, text=True)
    paths = [p for p in tracked.stdout.split("\0")
             if p and p not in (SELF, OWN_RULES, EE_GUARD) and not p.startswith(EE_DIST)
             and os.path.isfile(os.path.join(ROOT, p))]
    assert ".factory/" in build_bundle.NOT_SHIPPED and ".kcfactory/" in build_bundle.NOT_SHIPPED
    assert "README.md" in paths and "ee.lock" in paths
    assert any(p.startswith(EE_TREE + "docs/") for p in paths) and any(p.startswith(".factory/replay/") for p in paths)
    assert os.path.isfile(os.path.join(ROOT, EE_GUARD)) and os.path.isdir(os.path.join(ROOT, EE_DIST))
    hits = _hits([(p, Path(ROOT, p).read_bytes()) for p in paths])
    assert not hits, "\n".join(hits)


def test_the_tool_words_catch_what_697_names_and_not_the_english_words() -> None:
    """#697: each new pattern with a line it catches and one it must let through."""
    for line in ("the amazon-internal settings file", "on a dev desktop", "a Dev-Desktop", "ssh dev-dsk-me-2a",
                 "see phonetool", "sim.amazon.com/issues/X", "https://t.corp.example/x", "a Quip doc",
                 "the Midway sign-in page", "Guardian runs", "ticket D123456789", "kcws-home",
                 "https://dabc1234567890.cloudfront.net/x", "e2abcdefghijkl.cloudfront.net"):
        assert banned(line), line
    for line in ("restart midway", "click, so a run aborted itself midway", "a guardian angel", "équipe",
                 "a quipu", "development desktop app", "https://d111111abcdef8.cloudfront.net/x",
                 "`https://<id>.cloudfront.net` address", "the default cloudfront.net certificate",
                 "D12345", "D12345678901", "simple.amazonaws.com", "t.corporate", "www.amazon.com"):
        assert not banned(line), line


# #265: the tree is published as it is. No folder is left out: the owner's name, the internal
# GitLab, its project bot accounts and a home folder of a real person are nowhere, EE's tree,
# the recorded replay states and the docs included. `factory.yml` is the one exception: it is
# the running factory's own configuration and names the real owner and host, so the names come
# from it and this file names none of them.
INTERNAL_EXCEPTION = "factory.yml"


def _internal_pattern() -> re.Pattern:
    import yaml

    from urllib.parse import urlparse

    rules = yaml.safe_load(Path(ROOT, INTERNAL_EXCEPTION).read_text(encoding="utf-8"))
    words = [re.escape(h) for h in rules["humans"]]
    words.append(re.escape(urlparse(rules["forge"]["url"]).hostname))
    # A project access token's bot is `project_<id>_bot_<hash>`: the project's own prefix.
    bots = {m.group(0) for n in (*rules.get("crew", []), *rules.get("merger", []), *rules.get("triager", []))
            if (m := re.match(r"project_\d+_bot", n))}
    words += [re.escape(b) for b in sorted(bots)]
    # `/Users/` with a capital U only: `/users/` is a forge API route.
    return re.compile(r"(?i:" + "|".join(words) + r")|/Users/(?!(?:me|you|alice|maria|<[^>]*>)\b)[\w.-]+")


INTERNAL = _internal_pattern()


def _internal_hits(paths: list[str], read) -> list[str]:
    out = []
    for p in paths:
        try:
            text = read(p).decode("utf-8")
        except UnicodeDecodeError:
            continue
        out += [f"{p}:{n}: {ln.strip()[:120]}" for n, ln in enumerate(text.splitlines(), 1) if INTERNAL.search(ln)]
    return out


def test_internal_pattern_catches_what_265_names() -> None:
    import yaml

    rules = yaml.safe_load(Path(ROOT, INTERNAL_EXCEPTION).read_text(encoding="utf-8"))
    for line in (f"author: {rules['humans'][0]}", rules["forge"]["url"] + "/x/y", rules["merger"][0],
                 f"in /Users/{rules['humans'][0]}/ir-ee/home", "/Users/bob/.kiro"):
        assert INTERNAL.search(line), line
    for line in ("/Users/me/ee-config", "C:/Users/alice", "/Users/maria/.kirocrew", "/Users/<name>/x",
                 "https://gitlab.example.com/team/app", "ada@contoso.com", "GET /users/current.json",
                 "project_12_bot_ab"):
        assert not INTERNAL.search(line), line


@pytest.mark.repo_wide  # #265: checks the repository as a whole
def test_the_tree_names_no_internal_person_host_or_path() -> None:
    tracked = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], check=True, capture_output=True, text=True)
    paths = [p for p in tracked.stdout.split("\0")
             if p and p not in (SELF, INTERNAL_EXCEPTION) and os.path.isfile(os.path.join(ROOT, p))]
    assert any(p.startswith(".factory/replay/") for p in paths) and any(p.startswith(EE_TREE + "docs/") for p in paths)
    hits = _internal_hits(paths, lambda p: Path(ROOT, p).read_bytes())
    assert not hits, f"{len(hits)} lines name an internal person, host or path:\n" + "\n".join(hits[:60])


def test_ee_docs_name_no_internal_tools_or_hosts() -> None:
    ee_repo = os.environ.get("EE_REPO")
    if not ee_repo:
        pytest.skip("EE_REPO (an Issue Radar EE checkout with ee.lock's commit) is not set")
    lock = ee_pin.read_lock(Path(ROOT, "ee.lock").read_text(encoding="utf-8"))
    docs = build_bundle.ee_docs(Path(ee_repo), lock["commit"])
    hits = _hits([(p, c) for p, c, _x in docs])
    assert not hits, "\n".join(hits)


# The repository's own files and EE's source tree: in the repository, never in the bundle.
NOT_SHIPPED = ("factory.yml", ".factory/", ".kcfactory/", ".gitlab/", "AGENTS.md", ".kiro/", "docs/agent-readiness.md",
               "docs/designs/", ".gitattributes", EE_TREE)


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_bundle_tree_ships_no_own_files_and_no_internal_names() -> None:
    """What `git archive` takes at HEAD (the bundle's installer files), not the tracked tree."""
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], check=True, capture_output=True, text=True)
    files = build_bundle.tree_files(Path(ROOT), head.stdout.strip())
    paths = [p for p, _c, _x in files]
    assert "README.md" in paths and "ee.lock" in paths
    leaked = [p for p in paths if p in NOT_SHIPPED or p.startswith(tuple(n for n in NOT_SHIPPED if n.endswith("/")))]
    assert not leaked, "\n".join(leaked[:20])
    hits = _hits([(p, c) for p, c, _x in files if p != SELF])
    assert not hits, "\n".join(hits)


def test_ees_own_release_build_gets_its_source_from_git_archive() -> None:
    """EE's release build takes its source with `git archive` of the commit, from inside its
    folder (apps/issue-radar-ee/tools/build-release.sh). An export-ignore on EE's tree hides
    it from that too, and the build then fails on a missing pyproject.toml (#30). So the bundle
    leaves EE out in tools/build_bundle.py (NOT_SHIPPED), not in .gitattributes."""
    import io
    import zipfile

    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], check=True, capture_output=True, text=True)
    out = subprocess.run(["git", "-C", os.path.join(ROOT, EE_TREE), "archive", "--format=zip", head.stdout.strip()],
                         check=True, capture_output=True).stdout
    names = set(zipfile.ZipFile(io.BytesIO(out)).namelist())
    # From inside the folder, git archive writes its paths relative to it: what build-release.sh reads.
    for f in ("pyproject.toml", "install.sh", "tools/build-release.sh"):
        assert f in names, f"git archive of HEAD in {EE_TREE} has no {f}"
    assert EE_TREE in build_bundle.NOT_SHIPPED  # and the bundle still leaves it out


# ---------------------------------------------------------------- the installed copy's path (#75)

ALLOWLIST = "tests/factory_path_allowlist.txt"
FACTORY_PATH = r"(?<![.\w-])factory/"


def _allowlist() -> tuple[list[str], set[tuple[str, str]]]:
    globs, lines = [], set()
    with open(os.path.join(ROOT, ALLOWLIST), encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.rstrip("\n")
            if not raw or raw.startswith("#"):
                continue
            path, _, rest = raw.partition("\t")
            if path.startswith("@"):  # a whole file or folder: `@<glob><TAB><why>`
                globs.append(path[1:])
            else:
                lines.add((path, rest))
    return globs, lines


def _in_glob(path: str, glob: str) -> bool:
    return fnmatch.fnmatchcase(path, glob) or (glob.endswith("/**") and path.startswith(glob[:-2]))


@pytest.mark.repo_wide  # it reads every tracked file, so no change selects it by coverage
def test_every_factory_path_hit_is_on_the_allowlist() -> None:
    """Design step 10 (`docs/designs/factory-lifecycle.md`, "Every place that names the path"): a
    line that names `factory/` is either the package's own source, a reading of the legacy layout,
    or a miss of the move to `.kcfactory/`. The allowlist holds the first two; a new hit fails
    here until it is fixed or listed, and an entry that matches nothing any more fails too."""
    globs, lines = _allowlist()
    out = subprocess.run(["git", "-C", ROOT, "grep", "-n", "-P", FACTORY_PATH], capture_output=True, text=True,
                         check=True).stdout.splitlines()
    seen, new = set(), []
    for hit in out:
        path, _, rest = hit.split(":", 2)
        if path == ALLOWLIST or any(_in_glob(path, g) for g in globs):
            continue
        key = (path, rest.strip())
        if key in lines:
            seen.add(key)
        else:
            new.append(f"{path}: {rest.strip()[:120]}")
    assert not new, "names factory/ (the installed copy is in .kcfactory/), or add it to " + ALLOWLIST + ":\n" + "\n".join(new)
    stale = sorted(f"{p}\t{l[:100]}" for p, l in lines - seen)
    assert not stale, "allowlist entries that match no line any more:\n" + "\n".join(stale)
    unused = [g for g in globs if not any(_in_glob(h.split(":", 1)[0], g) for h in out)]
    assert not unused, f"allowlist globs with no hit: {unused}"


# ---------------------------------------------------------------- the licence (#264)
#
# `apps/issue-radar-ee` is derived from Kiro Crew's Issue Radar, which is Apache-2.0, so the
# repository cannot say another licence anywhere.

APACHE = "Apache-2.0"
# Built from parts so this file does not name the old licence itself.
OLD_LICENCE = re.compile("|".join(["MIT" + "-0", "MIT" + " No Attribution"]), re.IGNORECASE)


def _tracked() -> list[Path]:
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, check=True).stdout
    return [Path(ROOT) / p for p in out.decode().split("\0") if p]


def _manifests(name: str) -> list[Path]:
    return sorted(p for p in _tracked() if p.name == name and "node_modules" not in p.parts)


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_licence_file_is_the_apache_2_text() -> None:
    text = (Path(ROOT) / "LICENSE").read_text(encoding="utf-8")
    assert text.lstrip().startswith("Apache License")
    assert "Version 2.0, January 2004" in text
    assert "END OF TERMS AND CONDITIONS" in text


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_readme_says_apache_2() -> None:
    readme = (Path(ROOT) / "README.md").read_text(encoding="utf-8")
    section = readme.split("\n## License\n", 1)[1].split("\n## ", 1)[0]
    assert f"{APACHE}. See `LICENSE`." in section


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_every_pyproject_and_package_json_says_apache_2() -> None:
    pyprojects, packages = _manifests("pyproject.toml"), _manifests("package.json")
    assert pyprojects and packages
    for path in pyprojects:
        project = tomllib.loads(path.read_text(encoding="utf-8")).get("project", {})
        assert project.get("license") == APACHE, f"{path}: license is {project.get('license')!r}"
    for path in packages:
        doc = json.loads(path.read_text(encoding="utf-8"))
        assert doc.get("license") == APACHE, f"{path}: license is {doc.get('license')!r}"
        lock = path.with_name("package-lock.json")
        if lock.is_file():
            root = json.loads(lock.read_text(encoding="utf-8"))["packages"][""]
            assert root.get("license") == APACHE, f"{lock}: the root package's license"


@pytest.mark.repo_wide  # it reads every tracked file, so no change selects it by coverage
def test_no_tracked_file_names_the_old_licence() -> None:
    hits = []
    for path in _tracked():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # a picture, a zip, a removed file
        if OLD_LICENCE.search(text):
            hits.append(str(path))
    assert hits == []


# ---------------------------------------------------------------- the open-source files (#266)

OPEN_SOURCE_FILES = ("NOTICE", "THIRD-PARTY-LICENSES.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md")


def _requirement_name(spec: str) -> str:
    """The package name of a requirement line such as ``PyJWT[crypto]==2.15.0``."""
    return re.split(r"[\s\[<>=!~;]", spec.strip(), maxsplit=1)[0]


def _named_dependencies() -> list[str]:
    names: list[str] = []
    for path in _manifests("pyproject.toml"):
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
        project = doc.get("project", {})
        specs = list(project.get("dependencies", []))
        for extra in project.get("optional-dependencies", {}).values():
            specs += extra
        specs += doc.get("build-system", {}).get("requires", [])
        names += [_requirement_name(s) for s in specs]
    for line in (Path(ROOT) / "requirements-dev.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(_requirement_name(line))
    for path in _manifests("package.json"):
        doc = json.loads(path.read_text(encoding="utf-8"))
        names += list(doc.get("dependencies", {})) + list(doc.get("devDependencies", {}))
    return names


def test_contributing_opens_the_merge_request_ready_from_the_start() -> None:
    """#480: a merge request is opened ready, not as a draft; no step marks it ready."""
    text = (Path(ROOT) / "CONTRIBUTING.md").read_text(encoding="utf-8")
    start = text.index("## Sending a change")
    steps = " ".join(text[start:text.index("\n## ", start + 1)].split())
    assert "**Open one merge request for the issue**, ready from the start" in steps
    assert "push to it until its checks are green" in steps
    assert "as a draft" not in steps and "Mark the merge request ready" not in steps
    assert re.findall(r"(?m)^(\d+)\. \*\*", text[start:text.index("\n## ", start + 1)]) == ["1", "2", "3"]


def test_contributing_says_where_the_work_happens() -> None:
    """#700: CONTRIBUTING.md opens with where the project is worked on and what a visitor of the
    GitHub copy can expect; its steps say they are the home repository's; the README's Develop
    says the copy has no CI yet."""
    text = (Path(ROOT) / "CONTRIBUTING.md").read_text(encoding="utf-8")
    headings = re.findall(r"(?m)^## (.+)$", text)
    assert headings[0] == "Where the work happens", headings
    start = text.index("## Where the work happens")
    section = " ".join(text[start:text.index("\n## ", start + 1)].split())
    for sentence in (
        "This project is developed in its home repository on GitLab, where its factory runs.",
        "A copy is published to GitHub with each release.",
        "Pull requests on the GitHub copy are not merged.",
        "An issue there is read by a maintainer, who carries it to the home repository; an answer may take a while.",
    ):
        assert sentence in section, sentence
    steps = text[text.index("## Sending a change"):]
    assert "These steps are those of the home repository on GitLab" in " ".join(steps.split()[:20])
    readme = " ".join((Path(ROOT) / "README.md").read_text(encoding="utf-8").split())
    develop = readme[readme.index("## Develop"):]
    assert "CI runs in the home repository on GitLab; the GitHub copy has none yet" in develop


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_the_open_source_files_are_there_and_not_stubs() -> None:
    for name in OPEN_SOURCE_FILES:
        text = (Path(ROOT) / name).read_text(encoding="utf-8")
        assert len(text.split()) >= 30, f"{name} is a stub"
    assert "apps/issue-radar-ee/UPSTREAM" in (Path(ROOT) / "NOTICE").read_text(encoding="utf-8")
    contributing = (Path(ROOT) / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "https://aws.amazon.com/security/vulnerability-reporting/" in contributing
    assert "https://aws.github.io/code-of-conduct" in (Path(ROOT) / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
    assert "sample code, not for production use without your own security review" in (
        Path(ROOT) / "README.md").read_text(encoding="utf-8")


@pytest.mark.repo_wide  # #160: checks the repository as a whole
def test_every_named_dependency_has_a_line_in_the_third_party_list() -> None:
    listed = (Path(ROOT) / "THIRD-PARTY-LICENSES.md").read_text(encoding="utf-8").lower()
    names = _named_dependencies()
    assert {"pyyaml", "pyjwt", "pytest", "react", "vite"} <= {n.lower() for n in names}
    rows = {line.split("|")[1].strip().strip("`").split("[")[0].lower()
            for line in listed.splitlines() if line.startswith("| ") and line.count("|") > 2}
    missing = sorted({n for n in names if n.lower() not in rows})
    assert missing == [], f"not in THIRD-PARTY-LICENSES.md: {missing}"

"""The checks of operation 3, the upgrade of the repository part: a legacy installed copy in
``factory/`` taken through the move to ``.kcfactory/`` (``docs/designs/factory-lifecycle.md``,
"Operation 3"; ``docs/designs/lifecycle-stand.md``, step 10).

    check.sh 3 --forge gitlab|github --repo <path> --issue <n> --token-file <the person's token>
             --gateway-url <factory gateway 1> --gateway-token-file <one-use dashboard token>

The repository is one ``trial-repo.sh new --installed-by <bundle>`` made, bound on factory
gateway 1 with the trial's config (``tester.md``, "Operation 3"). The forge is read as the person,
the gateway through EE's routes (``GET /steps``, ``GET /steps/runs``, ``GET /config/export``), as
in operation 2 (``op2.py``). it#d5 is it#b5 after the move.

Two lines of operation 3's Done when are shown by tests, not by this trial:

- "each refusal of the table is shown on a repository built for it": ``tests/test_upgrade.py``,
  ``test_a_legacy_copy_next_to_the_package_in_kcfactory_is_refused``,
  ``test_kcfactory_with_other_files_is_refused``, ``test_a_package_that_is_not_a_release_is_refused``
  and ``test_this_repositorys_own_move_is_refused_while_other_files_name_dotfactory``;
- "a crew's merge request that adds ``.kcfactory/`` to a legacy repository is not taken as the
  factory": ``apps/issue-radar-ee/tests/ee/test_ee_layout.py``,
  ``test_an_ungated_kcfactory_alone_is_unreadable``.

Standard library only.
"""
from __future__ import annotations

import re
import sys
import urllib.parse
from datetime import datetime

import op2
import step
from gateway import GatewayError

CHECKS = [
    ("it#d1", "the package is in .kcfactory/, the journal in .kcfactory/journal/",
     ".kcfactory/PACKAGE with a release tag line, .kcfactory/factory-merger.py; no package file in factory/; "
     "no journal file at the .kcfactory/ root, and .kcfactory/journal/ holds the journal"),
    ("it#d2", "the gate paths and the CI entry name .kcfactory/",
     "gate_paths of factory.yml has .kcfactory/** and no factory/**; the CI entry names .kcfactory/ "
     "(GitLab: the local include of .kcfactory/ci.gitlab.yml, none of factory/ci.gitlab.yml)"),
    ("it#d3", "the gateway runs the factory's merger and triage prompt from .kcfactory/",
     "the binding's merger step runs .kcfactory/factory-merger.py; its triager's prompt_file is in .kcfactory/"),
    ("it#d4", "the move's two merge requests, with the merger running between them",
     "item 1 (factory/ renamed to .kcfactory/) and item 4 (factory/factory-merger.py removed) approved by the "
     "person and merged by the merger; an ok merger run that started after item 1's merge and ended before "
     "item 4's, and one after item 4's"),
    ("it#d5", "the test issue went the whole way after the move",
     "as it#b5, the issue filed after item 4 merged"),
]

# The lines of the Done when that tests show (the docstring names them; test_trial_op3.py reads these).
CITED = {
    "each refusal of the table": ("tests/test_upgrade.py", (
        "test_a_legacy_copy_next_to_the_package_in_kcfactory_is_refused",
        "test_kcfactory_with_other_files_is_refused",
        "test_a_package_that_is_not_a_release_is_refused",
        "test_this_repositorys_own_move_is_refused_while_other_files_name_dotfactory")),
    "a crew's merge request that adds .kcfactory/": ("apps/issue-radar-ee/tests/ee/test_ee_layout.py", (
        "test_an_ungated_kcfactory_alone_is_unreadable",)),
}

NEW, OLD = ".kcfactory", "factory"
# tools/upgrade.py JOURNAL_FILE: the journal's files.
JOURNAL_FILE = re.compile(r"(README\.md|\d\d-[A-Za-z0-9._-]+\.md)\Z")
CI_INCLUDE = re.compile(r"""^\s*(?:-\s*)?(?:local:\s*)?['"]?/?(factory|\.kcfactory)/ci\.gitlab\.yml['"]?\s*(?:#.*)?$""")
RUNS_PAGE = 100


def when(iso: str | None) -> datetime | None:
    """A forge's or the gateway's ISO 8601 time (``Z``, milliseconds or not)."""
    if not iso:
        return None
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


class Op3(op2.Op2):
    def tree(self, path: str) -> list[dict] | None:
        """The entries (name, type) of a folder on the default branch, or None when it is not there."""
        key = ("tree", path)
        if key not in self._cache:
            ref = urllib.parse.quote(self.default_branch(), safe="")
            if self.kind == "gitlab":
                q = urllib.parse.quote(path, safe="")
                status, body = self.f.get(self.rp(f"/repository/tree?path={q}&ref={ref}&per_page=100"))
            else:
                status, body = self.f.get(self.rp(f"/contents/{path}?ref={ref}"))
            ok = status == 200 and isinstance(body, list)
            self._cache[key] = [{"name": e.get("name"), "dir": e.get("type") in ("tree", "dir")}
                                for e in body if isinstance(e, dict)] if ok else None
        return self._cache[key]

    def changes(self, num: int) -> list[tuple[str, str, str]]:
        """(change, old path, new path) of each file of a merge request: renamed, deleted or changed."""
        if self.kind == "gitlab":
            status, body = self.f.get(self.rp(f"/merge_requests/{num}/diffs?per_page=100"))
            out = []
            for d in body if status == 200 and isinstance(body, list) else []:
                kind = "renamed" if d.get("renamed_file") else "deleted" if d.get("deleted_file") else "changed"
                out.append((kind, d.get("old_path") or "", d.get("new_path") or ""))
            return out
        status, body = self.f.get(self.rp(f"/pulls/{num}/files?per_page=100"))
        out = []
        for d in body if status == 200 and isinstance(body, list) else []:
            kind = {"renamed": "renamed", "removed": "deleted"}.get(d.get("status"), "changed")
            out.append((kind, d.get("previous_filename") or d.get("filename") or "", d.get("filename") or ""))
        return out

    def merge_requests(self) -> list[dict]:
        if "mrs" not in self._cache:
            path = "/merge_requests?state=all&per_page=100" if self.kind == "gitlab" else "/pulls?state=all&per_page=100"
            status, body = self.f.get(self.rp(path))
            self._cache["mrs"] = body if status == 200 and isinstance(body, list) else []
        return self._cache["mrs"]

    def number(self, mr: dict) -> int:
        return int(mr["iid"] if self.kind == "gitlab" else mr["number"])

    def one(self, num: int) -> dict:
        status, body = self.f.get(self.rp(f"/merge_requests/{num}" if self.kind == "gitlab" else f"/pulls/{num}"))
        return body if status == 200 and isinstance(body, dict) else {}

    def approvers(self, num: int) -> set[str]:
        if self.kind == "gitlab":
            status, body = self.f.get(self.rp(f"/merge_requests/{num}/approvals"))
            return {(a.get("user") or {}).get("username") for a in (body or {}).get("approved_by", [])} \
                if status == 200 and isinstance(body, dict) else set()
        status, body = self.f.get(self.rp(f"/pulls/{num}/reviews?per_page=100"))
        return {(r.get("user") or {}).get("login") for r in body if r.get("state") == "APPROVED"} \
            if status == 200 and isinstance(body, list) else set()

    def items(self) -> dict[str, dict]:
        """{"1": merge request, "4": merge request} of the move, by what each changes: item 1
        renames files of factory/ into .kcfactory/, item 4 deletes factory/factory-merger.py."""
        if "items" not in self._cache:
            found: dict[str, dict] = {}
            for mr in self.merge_requests():
                # Closed without a merge. GitHub reports a merged pull request as closed too:
                # only its merged_at tells the two apart.
                if mr.get("state") == "closed" and (self.kind == "gitlab" or not mr.get("merged_at")):
                    continue
                ch = self.changes(self.number(mr))
                if "1" not in found and any(k == "renamed" and o.startswith(f"{OLD}/") and n.startswith(f"{NEW}/")
                                            for k, o, n in ch):
                    found["1"] = mr
                elif "4" not in found and any(k == "deleted" and o == f"{OLD}/factory-merger.py" for k, o, _ in ch):
                    found["4"] = mr
            self._cache["items"] = found
        return self._cache["items"]

    def merger_runs(self, since: datetime) -> list[dict]:
        """The binding's merger runs started at *since* or later, newest first, page by page."""
        bid = urllib.parse.quote(str(self.binding()["id"]), safe="")
        out, offset = [], 0
        while offset is not None:
            body = self.gw_get(f"/steps/runs?binding={bid}&step=merger&limit={RUNS_PAGE}&offset={offset}") or {}
            page = body.get("runs") or []
            out += page
            offset = body.get("next_offset")
            oldest = when(page[-1].get("started_at")) if page else None
            if not page or (oldest is not None and oldest < since):
                break
        return [r for r in out if (when(r.get("started_at")) or since) >= since]


# ---------------------------------------------------------------- it#d1

def d1(op: Op3) -> tuple[str, str]:
    branch = op.default_branch()
    if not branch:
        return "blocked", f"no default branch of {op.repo}"
    record = op.file(f"{NEW}/PACKAGE")
    bad = []
    if record is None:
        return "mismatch", f"no {NEW}/PACKAGE on {branch}"
    tags = [ln.split()[1] for ln in record.splitlines() if ln.startswith("tag ") and len(ln.split()) == 2]
    if not tags:
        bad.append(f"{NEW}/PACKAGE has no `tag` line: not a release's package")
    if op.file(f"{NEW}/factory-merger.py") is None:
        bad.append(f"no {NEW}/factory-merger.py")
    files = [ln.split(" ", 2)[2] for ln in record.splitlines() if ln.startswith("file ") and len(ln.split(" ")) == 3]
    legacy = [f"{OLD}/{p}" for p in sorted({*files, "PACKAGE", "factory-merger.py"}) if op.file(f"{OLD}/{p}") is not None]
    if legacy:
        bad.append(f"package files still in {OLD}/: {', '.join(legacy[:5])}")
    root = op.tree(NEW) or []
    loose = [f"{NEW}/{e['name']}" for e in root if not e["dir"] and JOURNAL_FILE.match(e["name"] or "")
             and e["name"] not in files]
    if loose:
        bad.append(f"journal files at the {NEW}/ root: {', '.join(loose)}")
    journal = op.tree(f"{NEW}/journal")
    if not journal:
        bad.append(f"no journal in {NEW}/journal/")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", (f"{branch}: {NEW}/PACKAGE of {tags[0]} ({len(files)} package files), {NEW}/factory-merger.py, "
                  f"none in {OLD}/; {len(journal)} journal entries in {NEW}/journal/")


# ---------------------------------------------------------------- it#d2

def d2(op: Op3) -> tuple[str, str]:
    yml = op.file("factory.yml")
    if yml is None:
        return "mismatch", f"no factory.yml on {op.default_branch() or 'the default branch'}"
    gates = op2.yml_list(yml, "gate_paths")
    bad = []
    if f"{NEW}/**" not in gates:
        bad.append(f"gate_paths of factory.yml has no {NEW}/**")
    if f"{OLD}/**" in gates:
        bad.append(f"gate_paths of factory.yml still has {OLD}/** (item 4 removes it)")
    if op.kind == "gitlab":
        ci = op.file(".gitlab-ci.yml")
        if ci is None:
            bad.append("no .gitlab-ci.yml")
        else:
            named = [m.group(1) for ln in ci.splitlines() if not ln.lstrip().startswith("#")
                     for m in [CI_INCLUDE.match(ln)] if m]
            if NEW not in named:
                bad.append(f".gitlab-ci.yml does not include {NEW}/ci.gitlab.yml")
            if OLD in named:
                bad.append(f".gitlab-ci.yml still includes {OLD}/ci.gitlab.yml")
        entry = f".gitlab-ci.yml includes {NEW}/ci.gitlab.yml"
    else:
        wf = op.file(".github/workflows/factory.yml")
        if wf is None:
            bad.append("no .github/workflows/factory.yml")
        elif f"{NEW}/" not in wf:
            bad.append(f".github/workflows/factory.yml names no {NEW}/")
        entry = f".github/workflows/factory.yml names {NEW}/"
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"gate_paths: {NEW}/**, no {OLD}/**; {entry}"


# ---------------------------------------------------------------- it#d3

def d3(op: Op3) -> tuple[str, str]:
    bid = op.binding()["id"]
    steps = [s for s in (op.gw_get("/steps") or {}).get("steps") or []
             if s.get("binding") == bid and s.get("step") == "merger"]
    bad = []
    run = [str(a) for a in (steps[0].get("run") or [])] if steps else []
    if not steps:
        bad.append(f"no merger step of {bid}")
    elif not any(a == f"{NEW}/factory-merger.py" or a.endswith(f"/{NEW}/factory-merger.py") for a in run):
        named = next((a for a in run if a.endswith("factory-merger.py")), " ".join(run)[:120])
        bad.append(f"the merger step of {bid} runs {named}, not {NEW}/factory-merger.py")
    doc = op.gw_get("/config/export") or {}
    entry = next((b for b in doc.get("bindings") or [] if b.get("id") == bid), {})
    triagers = [c for c in entry.get("crews") or [] if c.get("role") == "triager"]
    prompts = [str(c.get("prompt_file") or "") for c in triagers]
    if not triagers:
        bad.append(f"{bid} has no triager crew")
    else:
        off = [p or "(none)" for p in prompts if not p.startswith(f"{NEW}/")]
        if off:
            bad.append(f"the triager's prompt_file is {', '.join(off)}, not in {NEW}/")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", f"{bid}: the merger step runs {NEW}/factory-merger.py; triager prompt_file {', '.join(prompts)}"


# ---------------------------------------------------------------- it#d4

def d4(op: Op3) -> tuple[str, str]:
    items = op.items()
    missing = [f"item {i} ({what})" for i, what in (("1", f"{OLD}/ renamed to {NEW}/"),
                                                     ("4", f"{OLD}/factory-merger.py removed")) if i not in items]
    if missing:
        return "mismatch", f"no merge request of the move for {' and '.join(missing)}"
    mergers = set(op.role_logins().get("merger") or [])
    mark = "!" if op.kind == "gitlab" else "#"
    at: dict[str, datetime] = {}
    bad = []
    for i in ("1", "4"):
        num = op.number(items[i])
        one = op.one(num)
        merged = one.get("state") == "merged" if op.kind == "gitlab" else one.get("merged") is True
        by = (one.get("merged_by") or {}).get("username" if op.kind == "gitlab" else "login")
        if not merged:
            bad.append(f"{mark}{num} (item {i}) is not merged")
            continue
        if by not in mergers:
            bad.append(f"{mark}{num} merged by {by}, not the merger ({', '.join(sorted(mergers)) or 'none'})")
        if op.person() not in op.approvers(num):
            bad.append(f"{mark}{num} is not approved by the person ({op.person()})")
        t = when(one.get("merged_at"))
        if t is None:
            bad.append(f"{mark}{num} has no merge time")
        else:
            at[i] = t
    if bad:
        return "mismatch", "; ".join(bad)
    op._cache["item4_at"] = at["4"]
    runs = op.merger_runs(at["1"])
    ok = [(when(r.get("started_at")), when(r.get("ended_at"))) for r in runs if r.get("outcome") == "ok"]
    # Between the items: a run that started after item 1 merged and ended before item 4 merged,
    # so the run that merges item 4 is not the one that shows the merger kept running.
    between = [s for s, e in ok if s and e and at["1"] < s and e < at["4"]]
    after = [s for s, _e in ok if s and s > at["4"]]
    if not between:
        bad.append(f"no ok merger run that started after item 1 merged ({at['1']:%H:%M:%S}) and ended before "
                   f"item 4 merged")
    if not after:
        bad.append(f"no ok merger run after item 4 merged ({at['4']:%H:%M:%S})")
    if bad:
        return "mismatch", "; ".join(bad)
    return "ok", (f"item 1 {mark}{op.number(items['1'])}, item 4 {mark}{op.number(items['4'])}: approved by "
                  f"{op.person()}, merged by the merger; {len(between)} ok merger runs between them, "
                  f"{len(after)} after item 4")


# ---------------------------------------------------------------- it#d5

def d5(op: Op3) -> tuple[str, str]:
    status, actual = op2.b5(op)
    if status != "ok":
        return status, actual
    four = op._cache.get("item4_at")
    if four is None:
        return "blocked", "the move's item 4 was not found merged (it#d4): no time to read the test issue against"
    st, iss = op.f.get(op.rp(f"/issues/{op.issue}"))
    filed = when((iss or {}).get("created_at")) if st == 200 and isinstance(iss, dict) else None
    if filed is None:
        return "blocked", f"#{op.issue} has no creation time"
    if filed < four:
        return "mismatch", f"#{op.issue} was filed at {filed:%H:%M:%S}, before item 4 merged ({four:%H:%M:%S})"
    return "ok", actual + "; filed after item 4 merged"


# ---------------------------------------------------------------- the run

def run(ctx) -> None:
    op = Op3(ctx)
    expected = {cid: exp for cid, _, exp in CHECKS}
    why = op.need()
    for cid, fn in (("it#d1", d1), ("it#d2", d2), ("it#d3", d3), ("it#d4", d4), ("it#d5", d5)):
        if why:
            step.log(ctx.run, cid, "blocked", expected[cid], why)
            continue
        try:
            status, actual = fn(op)
        except (GatewayError, RuntimeError, ValueError, OSError) as e:
            status, actual = "blocked", str(e)
        except Exception as e:  # noqa: BLE001 - its record stays not_checked; the others still run
            print(f"{cid} died: {e.__class__.__name__}: {e}", file=sys.stderr)
            continue
        step.log(ctx.run, cid, status, expected[cid], actual)

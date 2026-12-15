"""EE (#272, step 4 of ``docs/designs/release-and-update.md``, section 7): the updater.

    python3 -I ee_updater.py <request file>

The factory gateway starts this script as a process of its own, outside its process group,
after the person's yes and after the gateway itself downloaded the bundle and checked its sha256
against the channel's index (items 1 to 4: the gateway holds the channel's login, this process
never holds a token). Operation B stops the gateway, so it cannot run from inside it.

What it does, items 5 and 6 of section 7, writing each step into the request file:

1. unpacks the bundle (``kirocrew-factory-<commit12>/``) next to the zip;
2. runs the checks operation B asks for before anything else: ``shasum -a 256 -c SHA256SUMS``
   and ``python3 tools/ee_pin.py zip ee/<EE zip>`` in the unpacked folder. A failure is the
   result ``check`` and nothing was changed;
3. unpacks the EE zip inside ``ee/`` and runs ``bash install.sh factory upgrade --home <home>`` with
   the mode of the request (``--when-it-suits`` or ``--now``, #340)
   from it: operation B, unchanged (it stops the factory, waits until crews are quiet, installs,
   checks, resumes, and puts the previous release back when a step fails);
4. reads ``<home>/factory.state.json`` for how it ended and writes the result and the last lines
   the command printed into the request file.

Standard library only: it runs while the app's own files are replaced. It never retries.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

#: The last lines of the upgrade's output kept for the dashboard.
KEPT_LINES = 30
MAX_LINE = 300
#: Operation B waits for quiet crews (when it suits: until the last turn ends; right now: at most
#: two minutes after its Hard stop), then installs, starts and verifies.
UPGRADE_TIMEOUT_SECS = 3 * 3600
#: The longest wait for quiet crews the Update button allows (#340): well inside the time limit
#: above, which leaves the install, the start and the verify an hour.
WAIT_QUIET_MINUTES = 120
CHECK_TIMEOUT_SECS = 300


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, doc: dict) -> None:
    """The request file, replaced whole and readable by its owner only."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".release-update.")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
        f.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _tail(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    clean = ["".join(c for c in ln if c == "\t" or ord(c) >= 0x20)[:MAX_LINE] for ln in lines]
    return clean[-KEPT_LINES:]


def _unzip(zip_path: Path, into: Path) -> Path:
    """Unpack *zip_path* into *into* and return its one top folder. A member that would land
    outside *into*, or a link, is refused."""
    into.mkdir(parents=True, exist_ok=True)
    root = into.resolve()
    with zipfile.ZipFile(zip_path) as z:
        tops = set()
        for info in z.infolist():
            target = (root / info.filename).resolve()
            if root not in target.parents and target != root:
                raise ValueError(f"{zip_path.name} names a file outside its folder: {info.filename[:80]}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"{zip_path.name} holds a symbolic link: {info.filename[:80]}")
            tops.add(info.filename.split("/", 1)[0])
        z.extractall(root)
    if len(tops) != 1:
        raise ValueError(f"{zip_path.name} has {len(tops)} top folders, not one")
    return root / tops.pop()


def _run(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout, text=True, errors="replace")
        return p.returncode, p.stdout
    except subprocess.TimeoutExpired as exc:
        out = exc.output.decode("utf-8", "replace") if isinstance(exc.output, bytes) else (exc.output or "")
        return 124, out + f"\n{cmd[0]}: no end after {timeout} seconds"
    except OSError as exc:
        return 127, f"{cmd[0]}: {exc.strerror or type(exc).__name__}"


def _sums(folder: Path) -> list[str]:
    """``shasum -a 256 -c SHA256SUMS``, or ``sha256sum -c`` where there is no shasum."""
    if shutil.which("shasum"):
        return ["shasum", "-a", "256", "-c", "SHA256SUMS"]
    return ["sha256sum", "-c", "SHA256SUMS"]


def digest(path: Path) -> str | None:
    """The sha256 of *path*, or ``None`` when there is no such file: what tells this run's
    ``factory.state.json`` from an earlier one (a clock can say the same second twice)."""
    import hashlib

    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _state(home: Path, before: str | None) -> dict | None:
    """``<home>/factory.state.json`` when this run of operation B wrote it (it differs from *before*)."""
    path = home / "factory.state.json"
    if digest(path) in (None, before):
        return None
    try:
        doc = _read(path)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def run(request: Path) -> int:
    doc = _read(request)
    home = Path(doc["home"])
    folder = Path(doc["folder"])
    zip_path = folder / doc["bundle"]

    def step(name: str, **kw) -> None:
        doc.update(step=name, **kw)
        _write(request, doc)

    def done(result: str, lines: list[str], **kw) -> int:
        doc.update(state="done", result=result, lines=lines, ended_at=_now(), **kw)
        _write(request, doc)
        return 0 if result == "ok" else 1

    # From here this process is the request file's only writer (the gateway wrote "starting").
    step("unpack", state="running", updater_pid=os.getpid(), updater_started_at=_now())
    try:
        bundle = _unzip(zip_path, folder / "unpacked")
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        return done("check", [f"the bundle could not be unpacked: {exc}"], reason="unpack")
    step("sums")
    rc, out = _run(_sums(bundle), bundle, CHECK_TIMEOUT_SECS)
    if rc != 0:
        return done("check", _tail(out), reason="sums")
    ee_zips = sorted((bundle / "ee").glob("issue-radar-ee-*.zip"))
    if len(ee_zips) != 1:
        return done("check", [f"the bundle holds {len(ee_zips)} EE zips in ee/, not one"], reason="ee_zip")
    step("pin")
    rc, out = _run([sys.executable, "-I", "tools/ee_pin.py", "zip", f"ee/{ee_zips[0].name}"], bundle, CHECK_TIMEOUT_SECS)
    if rc != 0:
        return done("check", _tail(out), reason="pin")
    try:
        ee = _unzip(ee_zips[0], bundle / "ee")
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        return done("check", [f"the EE zip could not be unpacked: {exc}"], reason="unpack")
    # The repository part runs this folder's install.sh check (upgrade.md, "The second phrase").
    before = digest(home / "factory.state.json")
    step("upgrade", ee_folder=str(ee), state_before=before)
    # The mode the person chose in the dialog (#340); a request of an older gateway has none and
    # waits as the upgrade did before.
    # When it suits is bounded here, below this run's own time limit: past it the upgrade resumes
    # its own Stop itself (`quiet`), where a kill at the limit would leave the factory stopped.
    mode = ["--now"] if doc.get("mode") == "now" else ["--when-it-suits", "--wait-quiet", str(WAIT_QUIET_MINUTES)]
    rc, out = _run(["bash", "install.sh", "factory", "upgrade", "--home", str(home), *mode], ee, UPGRADE_TIMEOUT_SECS)
    state = _state(home, before)
    lines = _tail(out)
    if state is None:
        return done("start" if rc else "ok", lines, gateway=None, exit=rc,
                    reason="factory.state.json was not written by this run")
    result = str(state.get("result") or ("ok" if rc == 0 else "start"))
    return done(result, lines, gateway=state.get("gateway"), exit=rc)


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python3 -I ee_updater.py <request file>", file=sys.stderr)
        return 2
    request = Path(argv[1])
    try:
        return run(request)
    except Exception as exc:  # noqa: BLE001 - the request file says how it ended, whatever happened
        try:
            doc = _read(request)
            doc.update(state="done", result=doc.get("result") or "check", ended_at=_now(),
                       lines=[f"the updater stopped: {type(exc).__name__}: {str(exc)[:200]}"])
            _write(request, doc)
        except Exception:  # noqa: BLE001
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

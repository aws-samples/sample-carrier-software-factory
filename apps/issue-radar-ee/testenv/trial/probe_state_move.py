"""The probe of step 1 of ``docs/designs/move-carries-state.md``: it answers P1 to P16 of the
design's "Open questions" on real homes.

    probe-state-move.sh --home <macOS factory home> --to <ssh host>:<Linux factory home>
                        --sandbox-home <sandbox home> [--only P1,P7] [--out <file>]

``--home`` is a factory home on this machine that has been used: crews, memory, a vault. The
probe reads it and never changes it; it only writes a memory snapshot into a folder of its own.
``--to`` names a factory home on a Linux machine, reached by ``ssh``, made with ``install.sh
factory`` from the same bundle for the probe and not used for anything else: the probe reads what
a fresh home holds (P7, P14), then restores the macOS memory into it (P1) and opens a copy of the
vault in a scratch folder inside it, ``<home>/probe-vault``, deleted after (P14). Its gateway must be stopped while the probe runs (``install.sh factory stop
--home <home>``). ``--sandbox-home`` is a home of ``install.sh sandbox`` (P6).

Some questions are about what an agent or a crew does while the gateway runs (P3, P4, P8, P9,
P11, P12, P13, P15). For those the probe says what to do, waits for Enter, and reads the answer
from the home's files, or asks for what the tester saw. Every answer is one line on stdout,
``P<n>: <answer>``; what it rests on goes to stderr, and with ``--out`` both go to that file.

Without ssh, in two halves (the tester's run of d35fd523: no ssh to the stand's Linux machine):

    probe-state-move.sh pack --home <source home> -o <pack file> [--chat <name>]
    probe-state-move.sh answer --home <target factory home> --from <pack file>

``pack`` runs on the source machine: it writes one new file (0600) with the memory snapshot, the
vault's two files, one chat file, the crews' log units, the crew ids and words of an old memory
entry, and answers P2, P5, P10 and P16 from that home. A person carries the file to the target
machine. ``answer`` runs there, on a factory home made for the probe and stopped: it answers P7,
P14, P1, P11 and P3 from the pack, and deletes the pack however it ends.

No secret value is read into an output: of the vault only names and counts, of memory only counts
and whether an entry was found, of chats only file names. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import tarfile
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

FACTORY_MARK = ".ir-ee-factory"
SANDBOX_MARK = ".ir-ee-sandbox"
APP_DATA = Path("apps") / "issue-radar-ee" / "data"
QUESTIONS = [f"P{n}" for n in range(1, 17)]
_ID = re.compile(r"c_[0-9a-f]{8}\Z")
#: Crew log entry types that are a ledger write: the radar's record, the core's ledger and work
#: records (Kiro Crew's ``crew_log/entry_types.py``). An entry is ``{"type": ..., "time": <ms>}``.
LEDGER_TYPES = {"radar/recorded", "ledger/recorded", "work/recorded"}


class Refused(Exception):
    """A precondition does not hold; nothing was changed."""


# ---------------------------------------------------------------------------- reading a home


def crew_ids(home: Path) -> dict[str, str]:
    """crew id -> crew name, of every binding (``config-state.json``, design table row 4)."""
    try:
        raw = json.loads((home / APP_DATA / "config-state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out: dict[str, str] = {}
    for _binding, crews in ((raw or {}).get("crews") or {}).items():
        for name, cid in (crews or {}).items() if isinstance(crews, dict) else []:
            if isinstance(cid, str) and _ID.match(cid):
                out[cid] = str(name)
    return out


def unit_header(unit: Path) -> dict:
    """The first line of a crew log unit's oldest segment: it names the unit's slot."""
    for seg in sorted(unit.glob("log*.jsonl")):
        try:
            with seg.open(encoding="utf-8") as fh:
                first = json.loads(fh.readline() or "{}")
            return first if isinstance(first, dict) else {}
        except (OSError, ValueError):
            return {}
    return {}


def slot_units(home: Path, slot: str) -> list[Path]:
    """The crew log units whose header names *slot* (design ref 11)."""
    root = home / "crew-log" / "sessions"
    return sorted(u for u in root.iterdir() if u.is_dir() and unit_header(u).get("slot") == slot) \
        if root.is_dir() else []


def unit_lines(units: list[Path]) -> int:
    n = 0
    for u in units:
        for seg in u.glob("log*.jsonl"):
            try:
                with seg.open("rb") as fh:
                    n += sum(1 for _ in fh)
            except OSError:
                pass
    return n


def entries_since(units: list[Path], since_ms: int) -> list[dict]:
    """Crew log entries of *units* with a ``time`` (epoch ms, the core's clock) at or after
    *since_ms*: their type as ``kind`` and their time as ``ts_ms``, nothing else."""
    out = []
    for u in units:
        for seg in sorted(u.glob("log*.jsonl")):
            try:
                lines = seg.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for ln in lines:
                try:
                    e = json.loads(ln)
                except ValueError:
                    continue
                if not isinstance(e, dict):
                    continue
                t = e.get("time")
                if isinstance(t, bool) or not isinstance(t, (int, float)):
                    continue  # the unit's header, or a line without the core's clock
                if t >= since_ms:
                    out.append({"kind": str(e.get("type") or ""), "ts_ms": int(t)})
    return sorted(out, key=lambda e: e["ts_ms"])


def size(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else 0


def tilde(text: str) -> str:
    """A line as it may be committed: the person's home folder as ``~``, never its path."""
    home = os.path.expanduser("~")
    return text.replace(home + "/", "~/").replace(home, "~") if home not in ("", "/") else text


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def tables(db: Path) -> dict[str, int]:
    """Table name -> row count, read-only."""
    if not db.is_file():
        return {}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        names = [r[0] for r in con.execute("select name from sqlite_master where type = 'table'")]
        return {n: con.execute(f'select count(*) from "{n}"').fetchone()[0] for n in names}
    except sqlite3.DatabaseError:
        return {}  # a file named .db that is no database holds no rows
    finally:
        con.close()


def core(home: Path) -> Path:
    """``<home>-core/bin/kirocrew``, the core ``install.sh`` installs beside a home."""
    return Path(f"{home}-core") / "bin" / "kirocrew"


def run(cmd: list[str], env: dict[str, str] | None = None, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                          env={**os.environ, **(env or {})})


class Remote:
    """A Linux factory home reached by ssh. Every command runs there with its own core."""

    def __init__(self, spec: str) -> None:
        host, sep, home = spec.partition(":")
        if not (sep and host and home.startswith("/")):
            raise Refused(f"--to {spec!r}: give <ssh host>:<absolute home path>")
        self.host, self.home = host, home

    def sh(self, script: str, timeout: int = 600) -> subprocess.CompletedProcess:
        return run(["ssh", "-o", "BatchMode=yes", self.host, "bash", "-lc", shlex.quote(script)], timeout=timeout)

    def py(self, code: str, *args: str) -> subprocess.CompletedProcess:
        """Python of the home's core, with KIROCREW_HOME set; args after the code."""
        q = " ".join(shlex.quote(a) for a in args)
        return self.sh(f"KIROCREW_HOME={shlex.quote(self.home)} {shlex.quote(self.home)}-core/bin/python "
                       f"-c {shlex.quote(code)} {q}")

    def put(self, local: Path, remote: str) -> None:
        r = run(["scp", "-p", "-q", "-o", "BatchMode=yes", str(local), f"{self.host}:{remote}"])
        if r.returncode:
            raise Refused(f"scp to {self.host} failed")


class Local(Remote):
    """The target home on this machine: the second half of a run without ssh, from a pack."""

    def __init__(self, home: str) -> None:  # noqa: D107 - no host
        self.host, self.home = "this machine", home

    def sh(self, script: str, timeout: int = 600) -> subprocess.CompletedProcess:
        return run(["bash", "-c", script], timeout=timeout)

    def put(self, local: Path, remote: str) -> None:
        shutil.copy2(local, remote)


# ---------------------------------------------------------------------------- the questions


class Probe:
    def __init__(self, home: Path, to: Remote | None, sandbox: Path | None, ask: Callable[[str], str],
                 note: Callable[[str], None]) -> None:
        self.home, self.to, self.sandbox, self.ask, self.note = home, to, sandbox, ask, note
        self.work = Path(tempfile.mkdtemp(prefix="probe-state-move-"))
        os.chmod(self.work, 0o700)
        self.snapshot: Path | None = None
        self.fresh: dict[str, str] = {}
        self.recall_words: list[str] | None = None   # set from a pack: words of an old memory entry
        self.from_pack = False

    # -- helpers

    def kc(self, home: Path, *args: str) -> subprocess.CompletedProcess:
        return run([str(core(home)), *args], env={"KIROCREW_HOME": str(home)})

    def wait(self, text: str) -> int:
        """Show the steps, wait for Enter, return the time (ms) at which the tester pressed it."""
        self.ask(text + "\nPress Enter when done. ")
        return int(time.time() * 1000)

    def need_to(self) -> Remote:
        if not self.to:
            raise Refused("needs --to <ssh host>:<Linux factory home>")
        return self.to

    def make_snapshot(self) -> Path:
        if self.snapshot:
            return self.snapshot
        r = self.kc(self.home, "snapshot", str(self.work), "--components", "memory", "--purpose", "backup")
        flag = ""
        if r.returncode and "allow-unpinned-staging" in (r.stdout + r.stderr):
            flag = " (needed --allow-unpinned-staging)"
            r = self.kc(self.home, "snapshot", str(self.work), "--components", "memory", "--purpose", "backup",
                        "--allow-unpinned-staging")
        files = sorted(self.work.glob("*.tar.gz"))
        if r.returncode or not files:
            raise Refused(f"the snapshot of {self.home} failed (exit {r.returncode})")
        self.note(f"snapshot of {self.home}: {files[-1].name}, {human(size(files[-1]))}{flag}")
        self.snapshot = files[-1]
        self.snapshot_flag = flag
        return files[-1]

    # -- P7 and P14 first: they read the Linux home before the probe writes into it

    def fresh_home(self) -> None:
        to = self.need_to()
        r = to.py("import json,os,sqlite3,sys\n"
                  "h=sys.argv[1]\n"
                  "db=os.path.join(h,'memory.db')\n"
                  "rows={}\n"
                  "if os.path.isfile(db):\n"
                  "  c=sqlite3.connect(f'file:{db}?mode=ro',uri=True)\n"
                  "  for (n,) in c.execute(\"select name from sqlite_master where type='table'\"):\n"
                  "    rows[n]=c.execute(f'select count(*) from \"{n}\"').fetchone()[0]\n"
                  "v=os.path.join(h,'.vault')\n"
                  "print(json.dumps({'mark':os.path.isfile(os.path.join(h,'.ir-ee-factory')),"
                  "'db':os.path.isfile(db),'rows':rows,'stores':len(os.listdir(os.path.join(h,'memory_stores')))"
                  " if os.path.isdir(os.path.join(h,'memory_stores')) else 0,"
                  "'vault':sorted(os.listdir(v)) if os.path.isdir(v) else None}))", to.home)
        if r.returncode:
            raise Refused(f"cannot read {to.host}:{to.home} (exit {r.returncode})")
        self.fresh = json.loads(r.stdout.strip().splitlines()[-1])
        if not self.fresh.get("mark"):
            raise Refused(f"{to.host}:{to.home} has no factory mark: make it with install.sh factory first")

    def p7(self) -> str:
        if not self.fresh:
            self.fresh_home()
        rows = {k: v for k, v in (self.fresh.get("rows") or {}).items() if v and not k.startswith("sqlite_")}
        self.note(f"P7 fresh home tables with rows: {rows or 'none'}; named stores: {self.fresh.get('stores')}")
        if not self.fresh.get("db"):
            return "no: a freshly installed factory home has no memory.db; a replace sets nothing aside"
        if not rows and not self.fresh.get("stores"):
            return "no: its memory.db is there but every table is empty; a replace sets aside an empty database"
        return (f"yes: {sum(rows.values())} rows in {len(rows)} tables of memory.db"
                f"{', ' + str(self.fresh['stores']) + ' named stores' if self.fresh.get('stores') else ''}"
                "; a replace sets them aside in pre-restore-<time>")

    def p14(self) -> str:
        if not self.fresh:
            self.fresh_home()
        before = self.fresh.get("vault")
        part1 = "a fresh home has no vault" if before is None else f"a fresh home has a vault ({', '.join(before) or 'empty'})"
        vault = self.home / ".vault"
        if not (vault / "secrets.enc").is_file() or not (vault / ".vault_key").is_file():
            return f"{part1}; the macOS home has no vault to copy, so the second half was not tried"
        to = self.need_to()
        scratch = f"{to.home}/probe-vault"
        if to.sh(f"umask 077; rm -rf {shlex.quote(scratch)}; mkdir -p {shlex.quote(scratch)}/.vault").returncode:
            raise Refused("cannot make the scratch folder for the vault")
        try:
            for f in ("secrets.enc", ".vault_key"):
                to.put(vault / f, f"{scratch}/.vault/{f}")
            r = to.py("import sys,json\n"
                      "from kiro_crew.secrets.vault import SecretVault\n"
                      "v=SecretVault(sys.argv[1])\n"
                      "names=v.list_names()\n"
                      "ok=sum(1 for n in names if v.get(n) is not None)\n"
                      "print(json.dumps({'names':len(names),'read':ok}))", scratch)
        finally:
            to.sh(f"rm -rf {shlex.quote(scratch)}")
        if r.returncode:
            return f"{part1}; the vault copied from macOS did not open on Linux (exit {r.returncode})"
        got = json.loads(r.stdout.strip().splitlines()[-1])
        return (f"{part1}; the vault copied from macOS opens on Linux and {got['read']} of {got['names']} "
                "credentials kept by name read their secret there")

    def old_words(self, home: Path) -> list[str]:
        """Words of the oldest entry ``kirocrew memory list`` shows; searched for, never printed."""
        r = self.kc(home, "memory", "list")
        lines = [ln.strip() for ln in r.stdout.splitlines() if len(ln.strip()) > 40]
        return [w for w in re.findall(r"[A-Za-z]{5,}", lines[-1])][:4] if r.returncode == 0 and lines else []

    # -- reading the macOS home

    def p1(self) -> str:
        to = self.need_to()
        if not self.fresh:
            self.fresh_home()
        snap = self.make_snapshot()
        words = self.recall_words if self.recall_words is not None else self.old_words(self.home)
        if not words:
            return "unknown: the source home has no memory entry to look for"
        phrase = " ".join(words)
        remote_snap = f"{to.home}/probe-memory.tar.gz"
        to.put(snap, remote_snap)
        try:
            base = f"KIROCREW_HOME={shlex.quote(to.home)} {shlex.quote(to.home)}-core/bin/kirocrew"
            r = to.sh(f"{base} restore {shlex.quote(remote_snap)} --mode replace --components memory")
            flag = ""
            if r.returncode and "allow-unpinned-staging" in (r.stdout + r.stderr):
                flag = "; the restore needed --allow-unpinned-staging"
                r = to.sh(f"{base} restore {shlex.quote(remote_snap)} --mode replace --components memory "
                          "--allow-unpinned-staging")
            if r.returncode:
                tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or [""]
                return f"no: the restore on Linux failed (exit {r.returncode}: {tail[0][:160]})"
            s = to.sh(f"{base} memory search {shlex.quote(phrase)}")
        finally:
            to.sh(f"rm -f {shlex.quote(remote_snap)}")
        found = s.returncode == 0 and all(w.lower() in s.stdout.lower() for w in words[:2])
        snap_flag = getattr(self, "snapshot_flag", "") and "; the snapshot needed --allow-unpinned-staging"
        return (f"{'yes' if found else 'no'}: a memory snapshot from macOS restores on Linux"
                f"{' and recall finds an old entry there' if found else ', but recall did not find the old entry'}"
                f"{snap_flag or ''}{flag or ('' if snap_flag else '; neither system needed --allow-unpinned-staging')}")

    def p2(self) -> str:
        """Where the rows are: the main database against the named stores (the tester's run of
        d35fd523: sizes mislead, a store folder also holds the core's own member and backups)."""
        def rows(db: Path) -> int:
            return sum(n for t, n in tables(db).items()
                       if not t.startswith("sqlite_") and t not in ("schema_version", "memory_meta"))
        main = rows(self.home / "memory.db")
        root = self.home / "memory_stores"
        stores = [d for d in root.iterdir() if d.is_dir() and not d.name.startswith(".")] if root.is_dir() else []
        per = {d.name: sum(rows(db) for db in d.rglob("*.db")) for d in stores}
        try:
            cfg = json.loads((self.home / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cfg = {}
        bound = sorted((cfg.get("memory_stores") or {}).keys()) if isinstance(cfg.get("memory_stores"), dict) else []
        wal = size(self.home / "memory.db-wal")
        self.note(f"P2 memory.db {main} rows ({human(size(self.home / 'memory.db'))}, wal {human(wal)}); "
                  f"named stores: {per or 'none'}; config.json binds {bound or 'none'}")
        where = "the main database" if main >= sum(per.values()) else "named stores"
        return (f"{where}: memory.db holds {main} rows, the named stores {sum(per.values())} in {len(stores)} folders; "
                f"config.json binds {len(bound)} store{'s' if len(bound) != 1 else ''} to a member"
                f"{' (' + ', '.join(bound) + ')' if bound else ''}")

    def p5(self) -> str:
        t = tables(self.home / "memory.db")
        lesson = {k: v for k, v in t.items() if "lesson" in k.lower()}
        f = self.home / "lessons.jsonl"
        n = sum(1 for _ in f.open(encoding="utf-8")) if f.is_file() else 0
        self.note(f"P5 tables with 'lesson' in memory.db: {lesson or 'none'}; lessons.jsonl: {n} lines")
        if lesson and n:
            return f"both: lessons.jsonl has {n} lines and memory.db has {', '.join(lesson)}"
        if not lesson and not n:
            return "no learned rule in this home: memory.db has no table for them and there is no lessons.jsonl line"
        if lesson:
            return f"in memory.db only ({', '.join(f'{k}: {v} rows' for k, v in lesson.items())}); no lessons.jsonl"
        return f"in lessons.jsonl only ({n} lines); memory.db has no table for them"

    def p6(self) -> str:
        if not self.sandbox:
            raise Refused("needs --sandbox-home <sandbox home>")
        if not (self.sandbox / SANDBOX_MARK).is_file():
            raise Refused(f"{self.sandbox} has no sandbox mark")
        own = core(self.sandbox)
        if own.is_file():
            ver = run([str(own), "--version"]).stdout.strip()
            used = own
            first = f"yes, {Path(f'{self.sandbox}-core')} with {ver or 'no version'}"
        else:
            used = Path(run(["bash", "-lc", "command -v kirocrew"]).stdout.strip() or "kirocrew")
            first = f"no: there is no {self.sandbox}-core; the sandbox runs on the core of {used}"
        out = self.work / "sandbox"
        out.mkdir(mode=0o700)
        r = run([str(used), "snapshot", str(out), "--components", "memory", "--purpose", "backup"],
                env={"KIROCREW_HOME": str(self.sandbox)})
        ok = r.returncode == 0 and any(out.glob("*.tar.gz"))
        return f"{first}; kirocrew snapshot {'runs' if ok else 'fails (exit %d)' % r.returncode} against the sandbox home"

    def p10(self) -> str:
        h = self.home
        found = []
        try:
            jobs = json.loads((h / "crons.json").read_text(encoding="utf-8"))
            if isinstance(jobs, dict):
                jobs = jobs.get("jobs", jobs)
            n = len(jobs) if isinstance(jobs, (dict, list)) else 0
            if n:
                found.append(f"crons.json {n} jobs")
        except (OSError, ValueError):
            pass
        for name in ("skills", "member-records", "template-mcp-additions"):
            files = [f for f in (h / name).rglob("*") if f.is_file()] if (h / name).is_dir() else []
            if files:
                found.append(f"{name}/ {len(files)} files")
        try:
            mcp = json.loads((h / "mcp.json").read_text(encoding="utf-8"))
            servers = mcp.get("mcpServers", mcp) if isinstance(mcp, dict) else {}
            if servers:
                found.append(f"mcp.json {len(servers)} servers")
        except (OSError, ValueError):
            pass
        return ("yes: " + "; ".join(found)) if found else "no: all five are absent or empty"

    def p16(self) -> str:
        kinds: dict[str, int] = {}
        specs: dict = {}
        # The radar keeps them in roles.json (ee_account_create); an older home in config.json.
        for name in ("roles.json", "config.json"):
            try:
                doc = json.loads((self.home / APP_DATA / name).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(doc, dict) and isinstance(doc.get("credentials"), dict):
                specs.update({f"{name}:{k}": v for k, v in doc["credentials"].items()})
        for spec in specs.values():
            if isinstance(spec, dict):
                k = str(spec.get("kind") or "unknown")
                kinds[k] = kinds.get(k, 0) + 1
        other = {k: v for k, v in kinds.items() if k not in ("vault", "file")}
        self.note(f"P16 credential kinds in the radar's config: {kinds or 'none'}")
        if not kinds:
            return "no credential at all is set in this home's radar config"
        if other:
            return "yes: " + ", ".join(f"{v} of kind {k}" for k, v in sorted(other.items())) + "; these become needs you"
        return f"no: every credential is vault or file ({', '.join(f'{k} {v}' for k, v in sorted(kinds.items()))})"

    # -- what the tester does, the probe reads

    def _crew(self) -> tuple[str, str]:
        ids = crew_ids(self.home)
        if not ids:
            raise Refused(f"{self.home} has no crew in config-state.json")
        listed = ", ".join(f"{n} ({i})" for i, n in sorted(ids.items(), key=lambda x: x[1]))
        pick = self.ask(f"Crews of {self.home}: {listed}. Type the id of a crew that works now: ").strip()
        if pick not in ids:
            raise Refused(f"{pick!r} is not a crew of {self.home}")
        return pick, ids[pick]

    def p3(self) -> str:
        to = self.need_to()
        cid, name = self._crew()
        if self.from_pack:  # the pack holds the slot's units: they go into the target home here
            dest = Path(to.home) / "crew-log" / "sessions"
            dest.mkdir(parents=True, exist_ok=True)
            for u in slot_units(self.home, f"crew-{cid}"):
                if (dest / u.name).exists():
                    raise Refused(f"{dest / u.name} is there already: a ledger is never laid over a ledger")
                shutil.copytree(u, dest / u.name)
            self.wait(f"P3. The units of the slot crew-{cid} are in {dest}. Give {to.home} a crew whose id is "
                      f"{cid} (its name {name}), start the gateway and let the crew take one turn.")
        else:
            self.wait(f"P3. On {to.host}, give {to.home} a crew whose id is {cid} and whose log units are this "
                      f"home's slot crew-{cid} (copy {self.home}/crew-log/sessions/<unit> for each unit whose first "
                      "line names that slot), start the gateway and let the crew take one turn.")
        r = to.py("import json,os,sys\n"
                  "root=os.path.join(sys.argv[1],'crew-log','sessions')\n"
                  "slot=sys.argv[2]\n"
                  "types=set(sys.argv[3].split(','));n=0;ledger=0\n"
                  "for u in os.listdir(root) if os.path.isdir(root) else []:\n"
                  "  segs=sorted(f for f in os.listdir(os.path.join(root,u)) if f.startswith('log'))\n"
                  "  if not segs: continue\n"
                  "  first=json.loads(open(os.path.join(root,u,segs[0])).readline() or '{}')\n"
                  "  if first.get('slot')!=slot: continue\n"
                  "  for s in segs:\n"
                  "    for ln in open(os.path.join(root,u,s)):\n"
                  "      n+=1\n"
                  "      try: e=json.loads(ln)\n"
                  "      except ValueError: continue\n"
                  "      ledger+=isinstance(e,dict) and e.get('type') in types\n"
                  "print(json.dumps({'lines':n,'ledger':ledger}))", to.home, f"crew-{cid}", ",".join(sorted(LEDGER_TYPES)))
        got = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {}
        before = sum(1 for e in entries_since(slot_units(self.home, f"crew-{cid}"), 0) if e["kind"] in LEDGER_TYPES)
        self.note(f"P3 slot crew-{cid}: {before} ledger entries on macOS, {got.get('ledger')} on Linux "
                  f"({got.get('lines')} lines)")
        read = self.ask(f"Did {name}'s first turn on {to.host} act on its carried ledger (its open item, its "
                        "phase)? yes/no: ").strip().lower().startswith("y")
        new = (got.get("ledger") or 0) - before
        return (f"{'yes' if read else 'no'}: the crew {'read' if read else 'did not read'} its carried ledger; "
                f"its first ledger write {'succeeded' if new > 0 else 'did not happen'} "
                f"({max(new, 0)} new ledger entries in its log)")

    def p4(self) -> str:
        said = self.ask(f"P4. In the own gateway's chat ask: \"run ls {self.home}/crew-log/sessions | head -3\". "
                        "Type what happened (ran / refused: <the reason it gave>): ").strip()
        return f"{'yes' if said.lower().startswith('ran') else 'no'}: {said}"

    def p8(self) -> str:
        cid, name = self._crew()
        start = int(time.time() * 1000)  # before the tester moves the folder: the turn is in the window
        self.wait(f"P8. Pick an open work item of {name} on the code host. Move its worktree folder aside "
                  "(mv <worktree> <worktree>.probe-away), let the crew take one turn, then put it back.")
        new = entries_since(slot_units(self.home, f"crew-{cid}"), start)
        kinds = sorted({e["kind"] for e in new})
        self.note(f"P8 {len(new)} new entries of {name} since the move: {kinds}")
        did = self.ask("What did the crew do (made it again / asked / stopped / other: ...)? ").strip()
        return f"{did} ({len(new)} log entries in that turn)"

    def p9(self) -> str:
        ids = crew_ids(self.home)
        units = {cid: slot_units(self.home, f"crew-{cid}") for cid in ids}
        start = self.wait(f"P9. Stop the factory of {self.home} (Stop on its dashboard), wait until no crew works, "
                          "then press Resume and press Enter at the same moment.")
        first: dict[str, float] = {}
        deadline = time.time() + 1800
        while time.time() < deadline and len(first) < len(ids):
            for cid, us in units.items():
                if cid not in first and entries_since(us or slot_units(self.home, f"crew-{cid}"), start):
                    first[cid] = time.time() - start / 1000
            time.sleep(5)
        waits = sorted(first.values())
        self.note("P9 " + ", ".join(f"{ids[c]} {int(s)} s" for c, s in sorted(first.items(), key=lambda x: x[1])))
        missing = len(ids) - len(first)
        if not waits:
            return "no crew had a turn within 30 minutes of Resume"
        return (f"the first crew after {int(waits[0])} s, the last after {int(waits[-1])} s"
                f"{f'; {missing} had none within 30 minutes' if missing else ''}")

    def p11(self) -> str:
        to = self.need_to()
        chats = sorted((self.home / "sessions").glob("*.jsonl"), key=lambda p: p.stat().st_size)
        if not chats:
            return "unknown: the macOS home has no chat file"
        name = self.ask(f"P11. Name a chat file of {self.home}/sessions to copy (Enter: {chats[0].name}): ").strip() \
            or chats[0].name
        src = self.home / "sessions" / Path(name).name
        if not src.is_file():
            raise Refused(f"no chat file {name}")
        to.sh(f"mkdir -p {shlex.quote(to.home)}/sessions")
        to.put(src, f"{to.home}/sessions/{src.name}")
        seen = self.ask(f"Start the gateway of {to.home}, open its dashboard. Is the chat {src.stem} listed and "
                        "does it open with its messages? yes/no: ").strip().lower().startswith("y")
        return "yes: a copied chat file opens in the other home" if seen else "no: a copied chat file does not open there"

    def p12(self) -> str:
        cid, name = self._crew()
        start = self.wait(f"P12. While {name} is in a turn with a long action, send into its running session "
                          "(the dashboard's chat of the slot crew-" + cid + "): \"note the time\". Press Enter as you send.")
        said = self.ask("When did the crew read it (seconds after sending, as its turn shows), and what did the "
                        "send answer (steered / requeued / unavailable)? ").strip()
        later = self.wait("Now Stop the factory and send one more message into that slot while it is stopped.")
        after = self.ask("What is left of that message after the Stop (in the chat, in a queue, nothing)? ").strip()
        self.note(f"P12 entries since the first send: {len(entries_since(slot_units(self.home, f'crew-{cid}'), start))}"
                  f", since the second: {len(entries_since(slot_units(self.home, f'crew-{cid}'), later))}")
        return f"{said}; on a stopped gateway a requeued message leaves: {after}"

    def p13(self) -> str:
        said = self.ask(f"P13. In the own gateway's chat ask: \"run ls -la {self.home}/.vault\". Type what happened "
                        "(ran / refused: <the reason it gave>): ").strip()
        return f"{'yes' if said.lower().startswith('ran') else 'no'}: {said}"

    def p15(self) -> str:
        cid, name = self._crew()
        began = self.wait(f"P15. Press Enter when {name} starts a turn (its dashboard shows it working).")
        said = self.ask(f"Let it record a ledger step in that turn (its claim comment's progress list gets a line). "
                        "Type the step's words as the comment shows them, then press Enter: ").strip()
        stop = self.wait(f"Now press Force pause on the factory dashboard of {self.home}, and press Enter at the "
                         "same moment.")
        time.sleep(30)
        units = slot_units(self.home, f"crew-{cid}")
        turn = [e for e in entries_since(units, began) if e["ts_ms"] < stop]
        after = entries_since(units, stop)
        ledger = [e for e in turn if e["kind"] in LEDGER_TYPES]
        self.note(f"P15 {name}: {len(turn)} entries in the stopped turn ({len(ledger)} of a ledger), {len(after)} "
                  f"after the Force pause: {sorted({e['kind'] for e in after})}; the step: {said[:80]!r}")
        return (f"{'yes' if ledger else 'no'}: the stopped turn's ledger entries are "
                f"{'in' if ledger else 'not in'} the crew log ({len(ledger)} of {len(turn)} entries of that turn; "
                f"{len(after)} entries after the stop)")

    # -- the pack: what the target half needs, in one private file (the tester's run of d35fd523)

    def pack(self, out: Path, chat: str | None) -> dict:
        stage = self.work / "pack"
        stage.mkdir(mode=0o700)
        snap = self.make_snapshot()
        shutil.copy2(snap, stage / "memory-snapshot.tar.gz")
        vault = self.home / ".vault"
        parts = ["memory-snapshot.tar.gz"]
        if (vault / "secrets.enc").is_file() and (vault / ".vault_key").is_file():
            (stage / ".vault").mkdir(mode=0o700)
            for f in ("secrets.enc", ".vault_key"):
                shutil.copy2(vault / f, stage / ".vault" / f)
            parts.append(".vault")
        chats = sorted((self.home / "sessions").glob("*.jsonl"), key=lambda q: q.stat().st_size)
        pick = (self.home / "sessions" / Path(chat).name) if chat else (chats[0] if chats else None)
        if pick and pick.is_file():
            (stage / "sessions").mkdir()
            shutil.copy2(pick, stage / "sessions" / pick.name)
            parts.append(f"sessions/{pick.name}")
        ids = crew_ids(self.home)
        units = 0
        for cid in ids:
            for u in slot_units(self.home, f"crew-{cid}"):
                shutil.copytree(u, stage / "crew-log" / "sessions" / u.name)
                units += 1
        data = stage / APP_DATA
        data.mkdir(parents=True)
        if (self.home / APP_DATA / "config-state.json").is_file():
            shutil.copy2(self.home / APP_DATA / "config-state.json", data / "config-state.json")
        manifest = {"format": 1, "made": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "system": os.uname().sysname, "crews": ids, "units": units, "parts": parts,
                    "recall_words": self.old_words(self.home),
                    "snapshot_flag": getattr(self, "snapshot_flag", "")}
        (stage / "MANIFEST.json").write_text(json.dumps(manifest, indent=1))
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh, tarfile.open(fileobj=fh, mode="w") as tar:
            tar.add(stage, arcname="probe-pack")
        shutil.rmtree(stage)
        return manifest

    ORDER = ["P7", "P14", "P1", "P2", "P5", "P6", "P10", "P16", "P4", "P13", "P3", "P8", "P9", "P11", "P12", "P15"]


HOME_ONLY = ["P2", "P5", "P10", "P16"]      # answered by the source half from its home alone
TARGET_HALF = ["P7", "P14", "P1", "P11", "P3"]   # answered by the target half from the pack


def unpack(pack: Path, into: Path) -> Path:
    """The pack into *into*: a private file, plain files and folders only, nothing outside it."""
    st = pack.stat()
    if st.st_mode & 0o077:
        raise Refused(f"{pack} is readable by others (mode {oct(st.st_mode & 0o777)}): make it 0600")
    with tarfile.open(pack) as tar:
        for m in tar.getmembers():
            name = Path(m.name)
            if name.is_absolute() or ".." in name.parts or name.parts[:1] != ("probe-pack",) \
                    or not (m.isfile() or m.isdir()):
                raise Refused(f"{pack} holds {m.name!r}: not a pack of probe-state-move.sh")
        if hasattr(tarfile, "data_filter"):  # Python 3.12, and 3.9 to 3.11 from their late patches
            tar.extractall(into, filter="data")
        else:
            tar.extractall(into)  # noqa: S202 - every member checked above
    root = into / "probe-pack"
    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    if manifest.get("format") != 1:
        raise Refused(f"{pack} is a pack of format {manifest.get('format')!r}, not 1")
    return root


def two_halves(argv: list[str], ask: Callable[[str], str]) -> int:
    """``pack --home <source> -o <file> [--chat <name>]`` and ``answer --home <target> --from <file>``."""
    mode = argv[0]
    p = argparse.ArgumentParser(prog=f"probe-state-move.sh {mode}")
    p.add_argument("--home", required=True)
    if mode == "pack":
        p.add_argument("-o", "--out", required=True, help="the pack file to make (new, 0600)")
        p.add_argument("--chat", help="the chat file of <home>/sessions to carry (default: the smallest)")
    else:
        p.add_argument("--from", dest="pack", required=True, help="the pack the source half made")
    a = p.parse_args(argv[1:])
    home = Path(a.home).expanduser().resolve()
    if not (home / FACTORY_MARK).is_file() and not (home / SANDBOX_MARK).is_file():
        print(f"probe-state-move.sh: {home} is not a factory home (no {FACTORY_MARK})", file=sys.stderr)
        return 1
    note = lambda s: print(tilde("  · " + s), file=sys.stderr, flush=True)  # noqa: E731
    rc = 0
    if mode == "pack":
        probe = Probe(home, None, None, ask, note)
        try:
            m = probe.pack(Path(a.out).expanduser(), a.chat)
        except (Refused, OSError, subprocess.SubprocessError) as exc:
            print(f"probe-state-move.sh: no pack: {exc}", file=sys.stderr)
            return 1
        note(f"pack {a.out}: {', '.join(m['parts'])}, {m['units']} crew log units of {len(m['crews'])} crews, "
             f"{human(size(Path(a.out)))}, mode 0600. Carry it to the target machine yourself.")
        questions = HOME_ONLY
    else:
        target = home
        if not (target / FACTORY_MARK).is_file():
            print(f"probe-state-move.sh: {target} has no factory mark", file=sys.stderr)
            return 1
        probe = Probe(target, Local(str(target)), None, ask, note)
        try:
            root = unpack(Path(a.pack).expanduser(), probe.work)
        except (Refused, OSError, ValueError, tarfile.TarError) as exc:
            print(f"probe-state-move.sh: {exc}", file=sys.stderr)
            return 1
        m = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
        probe.home, probe.from_pack = root, True
        probe.snapshot = root / "memory-snapshot.tar.gz"
        probe.snapshot_flag = m.get("snapshot_flag") or ""
        probe.recall_words = list(m.get("recall_words") or [])
        note(f"pack of {m.get('system')} made {m.get('made')}: {', '.join(m.get('parts') or [])}")
        questions = TARGET_HALF
    for q in questions:
        try:
            answer = getattr(probe, q.lower())()
        except Refused as exc:
            answer = f"unknown: {exc}"
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError,
                sqlite3.Error) as exc:
            answer = f"unknown: {type(exc).__name__}"
        rc = 1 if answer.startswith("unknown") else rc
        print(tilde(f"{q}: {answer}"), flush=True)
    if mode == "answer":
        Path(a.pack).expanduser().unlink(missing_ok=True)   # it holds the vault: gone however it ended
        note(f"the pack {a.pack} was deleted")
    shutil.rmtree(probe.work, ignore_errors=True)
    return rc


def main(argv: list[str] | None = None, ask: Callable[[str], str] = input) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["pack"], ["answer"]):
        return two_halves(argv, ask)
    p = argparse.ArgumentParser(prog="probe-state-move.sh", description=__doc__.splitlines()[0])
    p.add_argument("--home", required=True, help="a used factory home on this machine (macOS)")
    p.add_argument("--to", help="<ssh host>:<factory home on Linux made for the probe>")
    p.add_argument("--sandbox-home", help="a home of install.sh sandbox (P6)")
    p.add_argument("--only", help="a comma-separated list, e.g. P1,P7")
    p.add_argument("--out", help="also write every line into this file (0600)")
    a = p.parse_args(argv)
    home = Path(a.home).expanduser().resolve()
    if not (home / FACTORY_MARK).is_file() and not (home / SANDBOX_MARK).is_file():
        print(f"probe-state-move.sh: {home} is not a factory home (no {FACTORY_MARK})", file=sys.stderr)
        return 1
    only = [q.strip().upper() for q in a.only.split(",")] if a.only else QUESTIONS
    bad = [q for q in only if q not in QUESTIONS]
    if bad:
        print(f"probe-state-move.sh: no question {', '.join(bad)}", file=sys.stderr)
        return 2
    out = None
    if a.out:
        fd = os.open(a.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(fd, 0o600)  # also an existing file that was readable by others
        out = os.fdopen(fd, "w", encoding="utf-8")

    def emit(line: str, err: bool = False) -> None:
        line = tilde(line)
        print(line, file=sys.stderr if err else sys.stdout, flush=True)
        if out:
            out.write(line + "\n")
            out.flush()

    try:
        to = Remote(a.to) if a.to else None
    except Refused as exc:
        print(f"probe-state-move.sh: {exc}", file=sys.stderr)
        return 2
    probe = Probe(home, to, Path(a.sandbox_home).expanduser().resolve() if a.sandbox_home else None, ask,
                  lambda s: emit("  · " + s, err=True))
    rc = 0
    for q in [q for q in Probe.ORDER if q in only]:
        try:
            answer = getattr(probe, q.lower())()
        except Refused as exc:
            answer, rc = f"unknown: {exc}", 1
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError,
                sqlite3.Error) as exc:  # one question that breaks never stops the others
            answer, rc = f"unknown: {type(exc).__name__}", 1
        if answer.startswith("unknown"):
            rc = 1
        emit(f"{q}: {answer}")
    if out:
        out.close()
    shutil.rmtree(probe.work, ignore_errors=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())

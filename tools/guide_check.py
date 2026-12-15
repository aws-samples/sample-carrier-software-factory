"""The guide's check tool (`docs/designs/guide.md`, sections 3, 5, 6 and 7; #267).

    python3 tools/guide_check.py page <page folder>            the page's form; prints each problem
    python3 tools/guide_check.py take <page folder> <run folder> --bundle <commit>
                                                               copy the pictures a page names from a run
    python3 tools/guide_check.py pictures <run folder>         each picture of a run a page uses: the
                                                               page's copy and the new one, to compare
    python3 tools/guide_check.py walk <walk report>            the walk reached the end of the page
                                                               as it is now (its Do-hash)

`page` and `walk` exit 0 with no output when all is well, 1 with one line per problem. Each
problem names the page and, where there is one, the step. Standard library only; it reads
files of this repository and starts nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "guide"
WALKS = ROOT / "docs" / "runs" / "guide-walks"
TRIAL = ROOT / "apps" / "issue-radar-ee" / "testenv" / "trial"
INSTALL_SH = ROOT / "apps" / "issue-radar-ee" / "install.sh"
EE_CONFIG = ROOT / "apps" / "issue-radar-ee" / "bin" / "ee-config"

LANGS = ("text", "bash", "console", "mermaid", "yaml", "markdown")
#: Programs a person runs in their own terminal that no file of this repository describes.
OWN_PROGRAMS = ("ssh", "unzip", "kiro-cli", "shasum", "sha256sum", "loginctl")
SECRET_SLOT = re.compile(r"token|key|secret|password", re.I)
SLOT = re.compile(r"<([^<>\s][^<>]*)>")
STEP = re.compile(r"^## Step (\d+): (.+)$")
SUBSTEP = re.compile(r"^### (\d+)([a-z])\. (.+)$")
HELD = re.compile(r"^<!-- held-by: (\S+) -->$")
SOURCE = re.compile(r"^<!-- picture: (?P<op>\S+) (?P<name>[a-z0-9][a-z0-9-]*), (?P<forge>gitlab|github), "
                    r"trial (?P<trial>\S+)(?:, bundle (?P<bundle>\S+))? -->$")
IMAGE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<file>[^)\s]+)\)$")
LINK = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")
MAX_PICTURE = 400 * 1024
MAX_PICTURES = 12 * 1024 * 1024
FIRST_LINE = re.compile(r"^\*\*Work in:\*\* .+ · \*\*Before you start:\*\* .+")
LABELS = ("**Do.**", "**You should see:**", "**Compare:**", "<summary>If it went wrong</summary>")


def _norm(text: str) -> str:
    """Spaces and capitals do not count; markdown quote marks and emphasis neither."""
    text = re.sub(r"(?m)^\s*>\s?", " ", text)
    text = text.replace("`", "").replace("*", "")
    return re.sub(r"\s+", " ", text).strip().casefold()


def _pattern(sentence: str) -> re.Pattern:
    """A phrase or a command line as a pattern, each slot matching any words."""
    parts = SLOT.split(_norm(sentence))
    rx = "".join(re.escape(p) if i % 2 == 0 else r".+?" for i, p in enumerate(parts))
    return re.compile(rx)


def first_sentence(block: str) -> str:
    text = " ".join(line.strip() for line in block.strip().splitlines())
    m = re.match(r"(.+?[.?!:])(\s|$)", text)
    return m.group(1) if m else text


def _load_pictures():
    spec = importlib.util.spec_from_file_location("trial_pictures", TRIAL / "checks" / "pictures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _usage(path: Path) -> set[str]:
    """The words and options a script's own usage text lists: the comment block at its top."""
    words: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        if not line.startswith("#"):
            break
        words.update(re.findall(r"--?[A-Za-z][\w-]*|[a-z][\w-]*", line))
    return words


class Block:
    def __init__(self, lang: str, body: str, line: int, held: str | None, after: list[str]) -> None:
        self.lang, self.body, self.line, self.held, self.after = lang, body, line, held, after


class Page:
    """One page folder, read once."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.file = self.folder / "README.md"
        self.text = self.file.read_text(encoding="utf-8") if self.file.is_file() else ""
        self.lines = self.text.splitlines()
        self.stub = "<!-- stub -->" in self.lines
        self.reading = "<!-- reading page -->" in self.lines
        self.blocks: list[Block] = []
        self.steps: list[tuple[int, int, str]] = []   # (number, line index, heading)
        self._parse()

    def _parse(self) -> None:
        fence, lang, start, body, held = "", "", 0, [], None
        for i, line in enumerate(self.lines):
            s = line.strip()
            if fence:
                if s == fence:
                    after = self.lines[i + 1:i + 12]
                    self.blocks.append(Block(lang, "\n".join(body), start, held, after))
                    fence, held = "", None
                else:
                    body.append(line)
                continue
            m = re.match(r"^(`{3,}|~{3,})(\S*)\s*$", s)
            if m:
                fence, lang, start, body = m.group(1), m.group(2), i, []
                prev = next((self.lines[j].strip() for j in range(i - 1, -1, -1) if self.lines[j].strip()), "")
                h = HELD.match(prev)
                held = h.group(1) if h else None
                continue
            m = STEP.match(s)
            if m:
                self.steps.append((int(m.group(1)), i, s))

    def step_of(self, line: int) -> str:
        name = ""
        for n, at, heading in self.steps:
            if at <= line:
                name = f"step {n}"
        return name

    def where(self, line: int) -> str:
        rel = self.file.relative_to(ROOT) if self.file.is_relative_to(ROOT) else self.file
        step = self.step_of(line)
        return f"{rel}:{line + 1}" + (f" ({step})" if step else "")

    def do_hash(self) -> str:
        """sha256 over the step headings, phrases and commands, in order (a reading page: its
        headings and check boxes)."""
        parts: list[str] = []
        if self.reading:
            for line in self.lines:
                s = line.strip()
                if s.startswith("## ") or re.match(r"^- \[[ x]\] ", s):
                    parts.append(s)
        else:
            items = [(at, heading) for _n, at, heading in self.steps]
            items += [(b.line, f"{b.lang}\n{b.body.strip()}") for b in self.blocks if b.lang in ("text", "bash")]
            parts = [t for _at, t in sorted(items)]
        return hashlib.sha256("\n\n".join(parts).encode("utf-8")).hexdigest()

    def sources(self) -> list[tuple[int, re.Match]]:
        out = []
        for i, line in enumerate(self.lines):
            m = SOURCE.match(line.strip())
            if m:
                out.append((i, m))
        return out


# --- page ---------------------------------------------------------------------------------------

def check_page(folder: Path, walks: Path = WALKS) -> list[str]:
    page = Page(folder)
    if not page.text:
        return [f"{folder}: no README.md"]
    problems: list[str] = []
    p = problems.append
    title = page.lines[0] if page.lines else ""
    if not title.startswith("# "):
        p(f"{page.where(0)}: the first line is not the page's title")
    if page.stub:
        if "This page is not written yet" not in page.text:
            p(f"{page.where(0)}: a stub says \"This page is not written yet\"")
        return problems
    first = next((i for i, l in enumerate(page.lines[1:], 1) if l.strip() and not l.startswith("<!--")), None)
    if first is None or not FIRST_LINE.match(page.lines[first]):
        p(f"{page.where(first or 0)}: the first line after the title has \"Work in\" and \"Before you start\"")
    if any(l.lstrip().startswith(":::") for l in page.lines):
        p(f"{page.where(0)}: a workshop directive (a line that starts with :::) is left")
    headings = [(i, l) for i, l in enumerate(page.lines) if l.startswith("## ")]
    if not headings or headings[-1][1].strip() != "## What you have now":
        p(f"{page.where(headings[-1][0] if headings else 0)}: the last section is \"What you have now\"")
    if not page.reading:
        _check_steps(page, p)
    for b in page.blocks:
        _check_block(page, b, p)
    _check_pictures(page, p)
    _check_links(page, p)
    _check_walk(page, walks, p)
    return problems


def _check_steps(page: Page, p) -> None:
    if not page.steps:
        p(f"{page.where(0)}: no step (\"## Step 1: ...\")")
        return
    for k, (n, at, heading) in enumerate(page.steps, 1):
        if n != k:
            p(f"{page.where(at)}: steps are numbered from 1 without a gap: {k} expected, {n} found")
        if not re.match(r"^## Step \d+: [A-Za-z0-9 ]+$", heading):
            p(f"{page.where(at)}: a step heading has only letters, digits and spaces after its number")
    for i, line in enumerate(page.lines):
        if line.startswith("### ") and not SUBSTEP.match(line):
            p(f"{page.where(i)}: a third-level heading under a step is \"### Na. ...\"")
    ends = [at for _n, at, _h in page.steps[1:]] + [next(i for i, l in enumerate(page.lines)
                                                          if l.strip() == "## What you have now")
                                                     if "## What you have now" in page.text else len(page.lines)]
    for (n, at, _h), end in zip(page.steps, ends):
        body = page.lines[at + 1:end]
        found = []
        for label in LABELS:
            idx = next((j for j, l in enumerate(body) if l.strip().startswith(label)), None)
            if idx is None:
                p(f"{page.where(at)}: step {n} has no {label.strip('*').rstrip('.:') if '<' not in label else 'If it went wrong'}")
            found.append(idx)
        got = [x for x in found if x is not None]
        if got != sorted(got):
            p(f"{page.where(at)}: step {n} gives Do, You should see, Compare and If it went wrong in that order")
        own = [l for l in body if l.strip()]
        if own and own[0].startswith("> **Your own part.**"):
            for b in page.blocks:
                if at < b.line < at + 1 + len(body) and b.lang == "text":
                    p(f"{page.where(b.line)}: the person's own part tells no one to say a phrase in a chat")
        seen = "\n".join(body)
        if "**You should see:**" in seen and not re.search(r"\*\*You should see:\*\*[^\n]*(minute|second|hour|within)", seen):
            p(f"{page.where(at)}: step {n}'s You should see names a time")


def _check_block(page: Page, b: Block, p) -> None:
    if b.lang not in LANGS:
        p(f"{page.where(b.line)}: a fenced block is marked {', '.join(LANGS)}, not {b.lang or 'nothing'}")
        return
    if b.lang in ("text", "bash"):
        _check_slots(page, b, p)
    if b.lang == "text":
        if not b.held:
            p(f"{page.where(b.line)}: a phrase has a held-by line above it")
        else:
            _check_held_phrase(page, b, p)
        for slot in SLOT.findall(b.body):
            if SECRET_SLOT.search(slot):
                p(f"{page.where(b.line)}: a phrase has no slot for a secret (<{slot}>): no key goes into a chat")
    if b.lang == "bash":
        if not b.held:
            p(f"{page.where(b.line)}: a command has a held-by line above it")
        else:
            _check_held_command(page, b, p)


def _check_slots(page: Page, b: Block, p) -> None:
    under = "\n".join(b.after)
    for slot in dict.fromkeys(SLOT.findall(b.body)):
        if f"`<{slot}>`" not in under:
            p(f"{page.where(b.line)}: the slot <{slot}> has a line under the block that says where its value is")


def _held_text(page: Page, held: str, line: int, p) -> str | None:
    path = ROOT / held
    if not path.is_file():
        p(f"{page.where(line)}: held-by names {held}, which is not a file of this repository")
        return None
    return _norm(path.read_text(encoding="utf-8"))


def _check_held_phrase(page: Page, b: Block, p) -> None:
    if not (b.held.startswith("skills/kirocrew-factory/") or b.held == "README.md"):
        p(f"{page.where(b.line)}: a phrase is held by a skill text or README.md, not {b.held}")
        return
    text = _held_text(page, b.held, b.line, p)
    if text is None:
        return
    sentence = first_sentence(b.body)
    if not _pattern(sentence).search(text):
        p(f"{page.where(b.line)}: the phrase \"{sentence}\" does not stand in {b.held}")


def _check_held_command(page: Page, b: Block, p) -> None:
    held = b.held
    usage = None
    if held.endswith("install.sh") or held.endswith("bin/ee-config"):
        path = ROOT / held
        if not path.is_file():
            p(f"{page.where(b.line)}: held-by names {held}, which is not a file of this repository")
            return
        usage = _usage(path)
    skill = None if usage is not None else _held_text(page, held, b.line, p)
    for line in b.body.splitlines():
        cmd = line.split(" #", 1)[0].strip()
        if not cmd:
            continue
        words = cmd.split()
        prog = words[1] if words[0] == "bash" and len(words) > 1 else words[0]
        name = Path(prog).name
        if usage is not None and name in ("install.sh", "ee-config"):
            rest = [w for w in words[words.index(prog) + 1:] if not SLOT.fullmatch(w) and not w.startswith(("<", '"', "'", "/", "~", "."))]
            for w in rest:
                key = w.split("=", 1)[0]
                if key not in usage and re.match(r"^--?[A-Za-z]|^[a-z][\w-]*$", key):
                    p(f"{page.where(b.line)}: `{cmd}`: {key} is not in the usage text of {held}")
        elif skill is not None:
            if not _pattern(cmd).search(skill):
                p(f"{page.where(b.line)}: the command `{cmd}` does not stand in {held}")
        elif name not in OWN_PROGRAMS:
            p(f"{page.where(b.line)}: `{name}` is not a program a person runs themselves ({', '.join(OWN_PROGRAMS)})")


def _check_pictures(page: Page, p) -> None:
    names = _load_pictures().PICTURES
    sources = page.sources()
    images = [(i, IMAGE.match(l.strip())) for i, l in enumerate(page.lines) if IMAGE.match(l.strip())]
    for i, m in images:
        if not m.group("alt").strip():
            p(f"{page.where(i)}: the picture {m.group('file')} says in its square brackets what it shows")
        src = next((s for j, s in sources if j == i + 1), None)
        if src is None:
            p(f"{page.where(i)}: the picture {m.group('file')} has a source line under it")
            continue
        op, name = src.group("op"), src.group("name")
        if name not in {entry[0] for entry in names.get(op, [])}:
            p(f"{page.where(i)}: the picture \"{op} {name}\" is not in the trial's list (checks/pictures.py)")
        if src.group("trial") == "pending":
            p(f"{page.where(i)}: the picture \"{op} {name}\" is not taken yet (trial pending)")
            continue
        f = page.folder / m.group("file")
        if not f.is_file():
            p(f"{page.where(i)}: the picture file {m.group('file')} is missing")
        elif f.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            p(f"{page.where(i)}: {m.group('file')} is not a PNG")
        elif f.stat().st_size > MAX_PICTURE:
            p(f"{page.where(i)}: {m.group('file')} is larger than {MAX_PICTURE // 1024} KB")


def _check_links(page: Page, p) -> None:
    for i, line in enumerate(page.lines):
        for target in LINK.findall(line):
            if re.match(r"^[a-z]+://|^mailto:", target):
                continue
            path, _, anchor = target.partition("#")
            dest = (page.folder / path).resolve() if path else page.file
            if not dest.exists():
                p(f"{page.where(i)}: the link {target} resolves to no file")
                continue
            if anchor:
                readme = dest / "README.md" if dest.is_dir() else dest
                if readme.suffix == ".md" and anchor not in {_anchor(h) for h in _headings(readme)}:
                    p(f"{page.where(i)}: the link {target} names no heading of {readme.relative_to(ROOT)}")


def _headings(md: Path) -> list[str]:
    return [l.lstrip("#").strip() for l in md.read_text(encoding="utf-8").splitlines() if l.startswith("#")]


def _anchor(heading: str) -> str:
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", heading.strip().lower()))


def _check_walk(page: Page, walks: Path, p) -> None:
    report = walks / f"{page.folder.name}.md"
    if not report.is_file():
        p(f"{page.where(0)}: the page has no walk report ({report.relative_to(ROOT) if report.is_relative_to(ROOT) else report})")
        return
    for problem in check_walk(report, page.folder.parent):
        p(problem)


def check_pages(guide: Path = GUIDE, walks: Path = WALKS) -> list[str]:
    problems: list[str] = []
    total = 0
    for folder in sorted(d for d in guide.iterdir() if d.is_dir() and re.match(r"^\d\d-", d.name)):
        problems += check_page(folder, walks)
        total += sum(f.stat().st_size for f in folder.glob("*.png"))
    if total > MAX_PICTURES:
        problems.append(f"{guide}: the pictures of the guide are {total // 1024} KB, more than {MAX_PICTURES // 1024 // 1024} MB")
    return problems


# --- walk ---------------------------------------------------------------------------------------

#: The results that pass: the walker reached the page's last section (walker.md, "The report"),
#: as it writes it with or without the count of its stumbles (and one bracket that only names
#: their steps, such as "(Steps 2, 4, 5, 8; Step 4 in two rows)"), nothing after it: never a
#: walk that ended earlier or was cut after.
PASSED = 'reached "What you have now"'
_STEPS = r"(?:[Ss]teps? )?\d+(?:-\d+)?(?: in \w+ rows)?"
PASSED_WITH_STUMBLES = re.compile(rf'^reached "What you have now" with \d+ stumbles?'
                                  rf'(?: \({_STEPS}(?:(?:[,;]| and) {_STEPS})*\))?$')

#: The one `helped` or `stumbled` row that passes: the owner accepted it, on a date (!532, and
#: #735 for `stumbled`). Only the owner grants it; a crew never writes this form on its own word.
#: This check reads files only and cannot tell who wrote the row: the merger merges a merge
#: request that adds or changes one only with a person's approval at its head (#808,
#: fcore.WALK_ACCEPTED, the same form).
ACCEPTED = re.compile(r"^(helped|stumbled) \(accepted by the owner, \d{4}-\d{2}-\d{2}\): \S")


def _walk_rows(text: str) -> list[tuple[str, str]]:
    """(step, verdict) of each row of the report's step table: the first column and the last,
    with Markdown bold taken off."""
    rows = []
    for line in text.splitlines():
        cells = [c.strip().replace("**", "") for c in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) < 2 or set(cells[0]) <= set("-: "):
            continue
        if cells[0].lower() == "step":
            continue
        rows.append((cells[0], cells[-1]))
    return rows


def _walk_failed(result: str, text: str) -> str:
    """Why a walk does not pass, or "" when it does (#357). Since 2026-11-23 a walker notes a
    stumble and goes on to the page's end, so a result is more than "reached" or "stopped":
    the page's last section reached, and no stumble, no step where the operator helped and no
    step cut, unless the owner accepted that stumble or help in the row (ACCEPTED). A `stopped`
    row never passes. The first reason found is named, its step with it."""
    for step, verdict in _walk_rows(text):
        v = verdict.lower()
        if v.startswith("stopped") or (v.startswith("stumbled") and not ACCEPTED.match(verdict)):
            return f"a stumble at step {step} ({verdict})"
        if v.startswith("helped") and not ACCEPTED.match(verdict):
            return f"the operator helped at step {step} ({verdict})"
    if result != PASSED and not PASSED_WITH_STUMBLES.match(result):
        if "stumble" in result.lower():
            return f"the result names stumbles: {result}"
        return f"it ended before the page's last section: {result}"
    return ""

def accepted_rows(report: Path) -> list[tuple[str, str]]:
    """The report's `helped` and `stumbled` rows the owner accepted, so the walk command keeps
    them in sight."""
    return [(s, v) for s, v in _walk_rows(Path(report).read_text(encoding="utf-8")) if ACCEPTED.match(v)]


def check_walk(report: Path, guide: Path = GUIDE) -> list[str]:
    lines = Path(report).read_text(encoding="utf-8").splitlines()[:5]
    keys = ("Page", "Do-hash", "Bundle", "Trial", "Result")
    head = {}
    for key, line in zip(keys, lines + [""] * 5):
        if not line.startswith(f"{key}: "):
            return [f"{report}: its first five lines are {', '.join(keys)}; \"{key}:\" is missing"]
        head[key] = line[len(key) + 2:].strip()
    page_file = ROOT / head["Page"]
    folder = page_file.parent if page_file.is_file() else Path(guide) / Path(head["Page"]).parent.name
    if not (folder / "README.md").is_file():
        return [f"{report}: the page {head['Page']} is not there"]
    problems = []
    why = _walk_failed(head["Result"], Path(report).read_text(encoding="utf-8"))
    if why:
        problems.append(f"{report}: the walk does not pass: {why}")
    want = Page(folder).do_hash()
    if head["Do-hash"] != want:
        problems.append(f"{report}: the walk is of another text of the page (Do-hash {head['Do-hash'][:12]}, "
                        f"the page is {want[:12]}): its steps, phrases or commands changed, walk it again")
    return problems


# --- take and pictures --------------------------------------------------------------------------

def take(folder: Path, run: Path, bundle: str) -> list[str]:
    """Copy the pictures the page's source lines name from the run's shots-<forge>/ into the
    page folder, unchanged, and write the trial id and the bundle's commit into the lines."""
    page = Page(folder)
    pics = _load_pictures()
    trial = Path(run).name
    done, lines = [], list(page.lines)
    for i, m in page.sources():
        src = pics.folder(run, m.group("forge"))
        found = sorted(f for f in src.glob(f"*-{m.group('name')}.png")) if src.is_dir() else []
        if not found:
            done.append(f"missing: {m.group('op')} {m.group('name')} in {src}")
            continue
        img = IMAGE.match(lines[i - 1].strip()) if i else None
        target = page.folder / (img.group("file") if img else f"{m.group('name')}.png")
        shutil.copyfile(found[-1], target)
        lines[i] = f"<!-- picture: {m.group('op')} {m.group('name')}, {m.group('forge')}, trial {trial}, bundle {bundle} -->"
        done.append(f"took: {target.relative_to(ROOT) if target.is_relative_to(ROOT) else target}")
    page.file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return done


def pictures(run: Path, guide: Path = GUIDE) -> list[str]:
    """For each picture of the run that a page uses: the page's copy and the new one."""
    pics = _load_pictures()
    out = []
    for folder in sorted(d for d in guide.iterdir() if d.is_dir()):
        page = Page(folder)
        for i, m in page.sources():
            src = pics.folder(run, m.group("forge"))
            new = sorted(src.glob(f"*-{m.group('name')}.png")) if src.is_dir() else []
            img = IMAGE.match(page.lines[i - 1].strip()) if i else None
            if new and img:
                out.append(f"{page.folder / img.group('file')}\t{new[-1]}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="guide_check.py", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("page"); a.add_argument("folder", type=Path)
    a = sub.add_parser("take"); a.add_argument("folder", type=Path); a.add_argument("run", type=Path)
    a.add_argument("--bundle", required=True)
    a = sub.add_parser("pictures"); a.add_argument("run", type=Path)
    a = sub.add_parser("walk"); a.add_argument("report", type=Path)
    args = ap.parse_args(argv)
    if args.cmd == "page":
        out = check_page(args.folder.resolve())
    elif args.cmd == "walk":
        out = check_walk(args.report.resolve())
        for step, verdict in accepted_rows(args.report.resolve()):
            what = "a stumble" if verdict.startswith("stumbled") else "the operator helped"
            print(f"{args.report}: accepted: {what} at step {step} ({verdict})")
    elif args.cmd == "take":
        print("\n".join(take(args.folder.resolve(), args.run, args.bundle)))
        return 0
    else:
        print("\n".join(pictures(args.run)))
        return 0
    if out:
        print("\n".join(out))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())

"""Make the icons of Issue Radar EE and Factory Costs from their drawings (#736).

    python3 tools/app_icons.py --check
    python3 tools/app_icons.py --write --playwright <a node_modules folder with playwright> [--chromium <chrome>]

Each app keeps one drawing, `assets/icon.master.svg`: a 24-unit grid in two tones, written
`var(--ico-a)` and `var(--ico-b)`. A Kiro Crew gateway shows an installed app's icon as a plain
image, so the colours are fixed in three files made from the drawing (`COLOURS`):

- `assets/icon.png` and `assets/icon-dark.png` (`iconPath`, `iconPathDark`): 512x512, opaque,
  the drawing 384 px wide in the middle on the light or dark background;
- `ui/icons/nav-idle.svg` (`ui.pages[0].iconInactiveUrl`): the grey icon of a sidebar row
  that is not open, with no background.

`--check` compares each `nav-idle.svg` with what the drawing gives, with no browser. `--write`
writes both kinds again: the SVG as text, the PNGs through Chromium (Playwright's, from the
folder `--playwright` names) and Pillow, which drops the alpha channel the screenshot has.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The app folders whose `app.json` names the icons: the folder `kirocrew app install` copies.
APPS = {
    "issue-radar-ee": "apps/issue-radar-ee/app/issue-radar-ee",
    "factory-costs": "apps/factory-costs",
}
MASTER = "assets/icon.master.svg"
PNG_LIGHT = "assets/icon.png"
PNG_DARK = "assets/icon-dark.png"
NAV_IDLE = "ui/icons/nav-idle.svg"
#: The colours of the dashboard's default light and dark themes: (background, --ico-a, --ico-b).
COLOURS = {
    PNG_LIGHT: ("#EAF7F1", "#6D6D75", "#047558"),
    PNG_DARK: ("#142D2D", "#909098", "#00D492"),
    NAV_IDLE: (None, "#85858D", "#0BA77A"),
}
SIZE = 512
DRAWING = 384
VARS = re.compile(r"var\(--ico-([a-z])\)")


def _parts(master: str) -> tuple[str, str]:
    """The drawing's `<svg ...>` attributes and its inner content."""
    m = re.fullmatch(r"\s*<svg([^>]*)>(.*)</svg>\s*", master, re.S)
    if not m:
        raise SystemExit("refusing: the drawing is not one <svg> element")
    return m.group(1), m.group(2)


def coloured(master: str, a: str, b: str) -> str:
    """*master* with its two tones as fixed colours; any other variable is refused."""
    names = set(VARS.findall(master))
    if names - {"a", "b"} or "var(" in VARS.sub("", master):
        raise SystemExit(f"refusing: the drawing names other variables than --ico-a and --ico-b: {sorted(names)}")
    return VARS.sub(lambda m: a if m.group(1) == "a" else b, master)


def nav_idle(master: str) -> str:
    _bg, a, b = COLOURS[NAV_IDLE]
    return coloured(master, a, b).strip() + "\n"


def tile(master: str, which: str) -> str:
    """The 512x512 picture of a PNG: the background and the drawing 384 px wide in the middle."""
    bg, a, b = COLOURS[which]
    attrs, inner = _parts(coloured(master, a, b))
    attrs = re.sub(r'\s(xmlns|width|height)="[^"]*"', "", attrs)
    off = (SIZE - DRAWING) // 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">'
            f'<rect width="{SIZE}" height="{SIZE}" fill="{bg}"/>'
            f'<svg x="{off}" y="{off}" width="{DRAWING}" height="{DRAWING}"{attrs}>{inner}</svg></svg>')


def _render(svgs: dict[Path, str], playwright: Path, chromium: Path | None) -> None:
    from PIL import Image  # only --write needs it

    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for i, (out, svg) in enumerate(svgs.items()):
            src = Path(tmp) / f"{i}.svg"
            src.write_text(svg, encoding="utf-8")
            jobs.append({"svg": str(src), "png": str(Path(tmp) / f"{i}.png")})
        script = Path(tmp) / "render.mjs"
        script.write_text(
            f"import {{ chromium }} from {json.dumps(str(playwright / 'playwright' / 'index.mjs'))};\n"
            "import {readFileSync} from 'node:fs';\n"
            f"const jobs = {json.dumps(jobs)};\n"
            f"const browser = await chromium.launch({json.dumps({'executablePath': str(chromium)} if chromium else {})});\n"
            f"const page = await browser.newPage({{viewport: {{width: {SIZE}, height: {SIZE}}}, deviceScaleFactor: 1}});\n"
            "for (const j of jobs) {\n"
            "  await page.setContent(`<html><body style=\"margin:0\">${readFileSync(j.svg, 'utf8')}</body></html>`);\n"
            f"  await page.screenshot({{path: j.png, clip: {{x: 0, y: 0, width: {SIZE}, height: {SIZE}}}}});\n"
            "}\n"
            "await browser.close();\n",
            encoding="utf-8",
        )
        subprocess.run(["node", str(script)], check=True)
        for (out, _svg), job in zip(svgs.items(), jobs):
            img = Image.open(job["png"]).convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="PNG", optimize=True)
            out.write_bytes(buf.getvalue())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    ap.add_argument("--playwright", type=Path, help="a node_modules folder that holds playwright")
    ap.add_argument("--chromium", type=Path, help="a Chromium to use instead of the one that playwright names")
    args = ap.parse_args(argv)
    bad = []
    pngs: dict[Path, str] = {}
    for name, folder in APPS.items():
        app = ROOT / folder
        master = (app / MASTER).read_text(encoding="utf-8")
        idle = nav_idle(master)
        if args.check:
            have = (app / NAV_IDLE).read_text(encoding="utf-8") if (app / NAV_IDLE).is_file() else None
            if have != idle:
                bad.append(f"{folder}/{NAV_IDLE}")
            continue
        (app / NAV_IDLE).parent.mkdir(parents=True, exist_ok=True)
        (app / NAV_IDLE).write_text(idle, encoding="utf-8")
        for which in (PNG_LIGHT, PNG_DARK):
            pngs[app / which] = tile(master, which)
    if args.check:
        for b in bad:
            print(f"{b} is not what {MASTER} gives: run python3 tools/app_icons.py --write", file=sys.stderr)
        return 1 if bad else 0
    if not args.playwright:
        ap.error("--write needs --playwright <node_modules folder>")
    _render(pngs, args.playwright, args.chromium)
    for p in [*pngs, *(ROOT / f / NAV_IDLE for f in APPS.values())]:
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

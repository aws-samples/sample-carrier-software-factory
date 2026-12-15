"""Screenshot the Factory Costs page with fixture data in headless Chrome.

    cd apps/factory-costs
    PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name after
    PYTHONPATH=. uv run --with playwright==1.64.0 python dev/shoot.py --name before --rev 9c6dbdd

Builds the preview harness (ui/vite.preview.config.ts), writes fixture JSON from
dev/fixture.py next to it, serves it on 127.0.0.1 and saves
design-system/preview/<name>-<theme>.png for the kiro-light and kiro-dark host
themes. --fc-theme picks the page theme (host, factory or a Kiro Crew palette slug); --out writes elsewhere. --rev renders App.tsx from another git revision. Uses the installed
Google Chrome (channel="chrome"), never a browser you have open.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import shutil
import subprocess
import sys
import threading
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
UI = APP / "ui"
DIST = UI / "preview" / "dist"
OUT = APP / "design-system" / "preview"
# The host's Tailwind runtime: the pre-design-system UI is styled with Tailwind
# classes that Kiro Crew compiles in the browser.
HOST_TAILWIND = Path("/Applications/KiroCrew.app/Contents/Resources/backend-dist/kirocrew-backend-arm64"
                     "/lib/python3.12/site-packages/kiro_crew/static/dist/vendor/tailwindcss-browser.js")


def build(rev: str | None) -> None:
    env = None
    if rev:
        src = subprocess.run(["git", "show", f"{rev}:apps/factory-costs/ui/src/App.tsx"], cwd=APP,
                             check=True, capture_output=True, text=True).stdout
        tmp = UI / "preview" / ".rev"
        tmp.mkdir(exist_ok=True)
        (tmp / "App.tsx").write_text(src)
        env = {**__import__("os").environ, "FC_APP": str(tmp / "App.tsx")}
    subprocess.run(["npx", "vite", "build", "--config", "vite.preview.config.ts", "--logLevel", "warn"],
                   cwd=UI, check=True, env=env)
    if HOST_TAILWIND.is_file():
        shutil.copy(HOST_TAILWIND, DIST / "tailwind.js")


def fixture(extra: list[str]) -> None:
    subprocess.run([sys.executable, str(APP / "dev" / "fixture.py"), str(DIST), *extra], cwd=APP, check=True)  # nosemgrep: python.lang.security.audit.dangerous-subprocess-use-audit - fixed argv, author-only dev script


def shoot(name: str, width: int, themes: list[str], fc_theme: str, out: Path, pick: str = "",
          loading: bool = False, refresh: bool = False, window: str = "") -> list[Path]:
    from playwright.sync_api import sync_playwright

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DIST))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    out.mkdir(parents=True, exist_ok=True)
    saved = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            for theme in themes:
                page = browser.new_page(viewport={"width": width, "height": 900}, device_scale_factor=1,
                                        timezone_id="UTC")  # fixture.py folds days in UTC
                page.goto(f"http://127.0.0.1:{srv.server_port}/index.html?theme={theme}&fc-theme={fc_theme}")
                page.wait_for_selector("text=Factory Costs")
                page.wait_for_timeout(1200)  # fixture fetch + tailwind runtime
                held = []
                if window:  # #608: the page with that window picked, as a person would pick it
                    page.click(f"button:has-text('{window}')")
                    page.wait_for_timeout(800)
                if pick:  # #546: the page as it is once a repository is picked in the toolbar
                    if loading:  # ... or while its numbers are on their way: the answer is held
                        page.route(f"**/summary-{pick}.json", lambda route: held.append(route))
                    page.select_option("select[aria-label=Repository]", pick)
                    page.wait_for_timeout(800)
                if refresh:  # #569: Refresh pressed; the fixture's read does not end, so "Reading…" stays
                    page.click("button:has-text('Refresh')")
                    page.wait_for_timeout(800)
                path = out / f"{name}-{theme.removeprefix('kiro-')}.png"
                page.screenshot(path=str(path), full_page=True)
                for route in held:
                    route.continue_()
                saved.append(path)
                page.close()
            browser.close()
    finally:
        srv.shutdown()
    return saved


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--rev", help="git revision whose App.tsx to render")
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--themes", default="kiro-light,kiro-dark")
    ap.add_argument("--fc-theme", default="host", help="host (follow Kiro Crew), factory, or a palette slug")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--pick", default="", help="the repository to pick in the toolbar first (#546)")
    ap.add_argument("--loading", action="store_true", help="with --pick: the page before its numbers come")
    ap.add_argument("--refresh", action="store_true", help="press Refresh before the screenshot (#569)")
    ap.add_argument("--window", default="", help="the window button to press first, e.g. '30 days' (#608)")
    ap.add_argument("fixture_args", nargs="*", help="passed to dev/fixture.py, e.g. -- --gitlab-error")
    args = ap.parse_args()
    if not args.no_build:
        build(args.rev)
    fixture(args.fixture_args)
    for path in shoot(args.name, args.width, args.themes.split(","), args.fc_theme, args.out.resolve(), args.pick,
                      args.loading, args.refresh, args.window):
        print(path)


if __name__ == "__main__":
    main()

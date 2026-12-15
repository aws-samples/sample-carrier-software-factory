"""#642: `deploy/beta-instance/deploy.sh` keeps the presigned URLs of the drop files off every
command line on the box.

Run: uv run --no-project --with pytest pytest tests/install

The script the box runs is built on this machine: one `fetch_lines` per drop file, sent through
SSM. These tests take `fetch_lines` out of `deploy.sh`, build the fetch script with it, and run
that script with a fake `curl` that records its arguments and its standard input. A presigned
URL lives 300 seconds and gives `secrets.yaml` to whoever has it; while the gateway still runs,
any process on the box can read `/proc/*/cmdline`.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

DEPLOY = Path(__file__).resolve().parents[2] / "deploy" / "beta-instance" / "deploy.sh"
URLS = {
    "secrets.yaml": "https://ir-ee-beta-drop.s3.eu-west-1.amazonaws.com/drop/x/secrets.yaml"
                    "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Credential=AKIDEXAMPLE%2F20261203"
                    "&X-Amz-Expires=300&X-Amz-Signature=0123456789abcdef",
    "ee.zip": "https://ir-ee-beta-drop.s3.eu-west-1.amazonaws.com/drop/x/ee.zip?X-Amz-Signature=fedcba9876543210",
}


def _function(name: str) -> str:
    text = DEPLOY.read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^{name}\(\) \{{\n.*?^\}}\n", text)
    assert m, f"no function {name} in {DEPLOY.name}"
    return m.group(0)


def _fetch_script() -> str:
    """The box's fetch script for the two files of URLS, as deploy.sh builds it."""
    calls = "".join(f"FETCH+=$'\\n'\"$(fetch_lines '{n}' '{u}')\"\n" for n, u in URLS.items())
    out = subprocess.run(["bash", "-c", _function("fetch_lines") + "FETCH='set -euo pipefail'\n" + calls
                          + 'printf "%s\\n" "$FETCH"'], capture_output=True, text=True, check=True)
    return out.stdout


def _fake_curl(tmp_path: Path) -> Path:
    """A `curl` that writes each call's arguments and standard input to the log, then writes
    the `-o` file."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    curl = bin_dir / "curl"
    curl.write_text('#!/bin/bash\nlog="$CURL_LOG"\nprintf "ARGS %s\\n" "$*" >>"$log"\n'
                    'printf "STDIN %s\\n" "$(cat)" >>"$log"\n'
                    'while [ $# -gt 0 ]; do [ "$1" = -o ] && { echo data > "$2"; shift; }; shift; done\n')
    curl.chmod(0o755)
    return bin_dir


def test_no_presigned_url_is_an_argument_of_a_process_on_the_box(tmp_path: Path) -> None:
    script = _fetch_script()
    log = tmp_path / "curl.log"
    bin_dir = _fake_curl(tmp_path)
    drop = tmp_path / "drop"
    drop.mkdir()
    r = subprocess.run(["bash", "-c", f'D={drop}\n' + script],
                       env={"PATH": f"{bin_dir}:/usr/bin:/bin", "CURL_LOG": str(log)},
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    seen = log.read_text()
    args = [line for line in seen.splitlines() if line.startswith("ARGS ")]
    assert len(args) == 2, seen
    for line in args:
        assert "X-Amz" not in line and "https://" not in line, line
        assert "--config -" in line
    for name, url in URLS.items():
        assert f'STDIN url = "{url}"' in seen, seen
        assert (drop / name).read_text() == "data\n"


def test_the_fetch_script_names_no_url_on_a_curl_line() -> None:
    """Every line of the script that calls curl carries no URL; the URL is on its own line of the
    here-document, which reaches curl on its standard input."""
    script = _fetch_script()
    curl_lines = [line for line in script.splitlines() if line.startswith("curl ")]
    assert len(curl_lines) == 2 and all("http" not in line for line in curl_lines), curl_lines
    assert 'FETCH+=$\'\\n\'"$(fetch_lines "$n" "$url")"' in DEPLOY.read_text(encoding="utf-8")
    assert not re.search(r"curl [^\n]*\$url", DEPLOY.read_text(encoding="utf-8"))

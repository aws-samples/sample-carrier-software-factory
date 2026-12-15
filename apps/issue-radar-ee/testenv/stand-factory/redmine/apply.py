"""Take setup.sh's encrypted output: decrypt the secrets with the run's private key,
put the Redmine API keys into secrets.yaml, write the admin password to its own
0600 file if asked, and render the Redmine variant of the ee-config. Nothing secret
is printed.

    apply.py <setup output> <private key> <out dir> <forge url> <redmine url> [<admin file>]
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import seed  # noqa: E402


def read_secrets(lines: list[str], key: Path) -> dict[str, str]:
    out = {}
    for line in lines:
        parts = line.split()
        if len(parts) == 3 and parts[0] == "EE-SECRET":
            ct = base64.b64decode(parts[2])
            r = subprocess.run(["openssl", "pkeyutl", "-decrypt", "-inkey", str(key),
                                "-pkeyopt", "rsa_padding_mode:oaep"], input=ct, capture_output=True, check=False)
            if r.returncode:
                raise seed.SeedError(f"cannot decrypt {parts[1]}")
            out[parts[1]] = r.stdout.decode()
    return out


def main(argv: list[str]) -> int:
    output, key, out, forge_url, redmine_url = argv[:5]
    admin_file = argv[5] if len(argv) > 5 else ""
    lines = Path(output).read_text().splitlines()
    for line in lines:  # everything but the ciphertexts, for the person running it
        if not line.startswith("EE-SECRET "):
            print(line)
    got = read_secrets(lines, Path(key))
    if not any(k.startswith("redmine_") for k in got):
        raise seed.SeedError("setup.sh returned no API keys")
    out_dir = Path(out)
    path = out_dir / "secrets.yaml"
    keys = {k: v for k, v in got.items() if k.startswith("redmine_")}
    have = seed.read_secrets(path)
    if any(have.get(k) != v for k, v in keys.items()):
        seed.write_secrets(path, keys)
        seed.log("wrote", f"secrets {path} ({', '.join(sorted(keys))})")
    else:
        seed.log("ok", f"secrets {path} (Redmine keys)")
    if admin_file and "admin_password" in got:
        # A new 0600 file put in place by rename: an existing file's mode or a
        # symlink at that path is never reused.
        tmp = Path(admin_file + ".tmp")
        tmp.unlink(missing_ok=True)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(got["admin_password"] + "\n")
        os.replace(tmp, admin_file)
        seed.log("wrote", f"Redmine admin password {admin_file} (0600)")
    host = urllib.parse.urlparse(forge_url).hostname or ""
    text = seed.render((HERE.parent / "ee-config.redmine.example.yaml").read_text(),
                       {"url": forge_url, "host": host, "redmine_url": redmine_url})
    cfg = out_dir / "multi-redmine.yaml"
    if cfg.exists() and cfg.read_text() == text:
        seed.log("ok", f"config {cfg}")
    else:
        cfg.write_text(text)
        os.chmod(cfg, 0o644)
        seed.log("wrote", f"config {cfg}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (seed.SeedError, OSError, ValueError) as e:
        print(f"error    {e}", file=sys.stderr)
        sys.exit(1)

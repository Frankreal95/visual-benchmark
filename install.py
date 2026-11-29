#!/usr/bin/env python3
"""Zero-bloat installer for visual-benchmark (AVB).

Installs Python dependencies, ensures Playwright Chromium is available,
symlinks `avb-check` into ~/.local/bin (without injecting resident agent skills),
and runs `python3 -m avb doctor`.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(cmd: list[str], check: bool = True) -> int:
    print(f"+ {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=str(ROOT), check=check).returncode


def main() -> int:
    print("Installing visual-benchmark dependencies...")
    run([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])

    # Ensure Playwright Chromium is installed
    chk = subprocess.run(
        [sys.executable, "-m", "avb", "doctor"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if "[FAIL] playwright:chromium" in chk.stdout:
        print("Installing Playwright Chromium...")
        run([sys.executable, "-m", "playwright", "install", "chromium"])

    avb_bin = ROOT / "avb-check"
    os.chmod(avb_bin, 0o755)
    local_bin = Path.home() / ".local" / "bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    target = local_bin / "avb-check"
    try:
        if target.is_symlink() or target.exists():
            target.unlink()
        target.symlink_to(avb_bin)
        print(f"Linked {target} -> {avb_bin}")
    except Exception as exc:
        print(f"Note: could not link {target}: {exc}")

    print("\nRunning avb doctor...")
    return run([sys.executable, "-m", "avb", "doctor"], check=False)


if __name__ == "__main__":
    raise SystemExit(main())

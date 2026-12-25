"""
installer/build_installer.py — Compile the Inno Setup installer.

Prerequisites:
  - Inno Setup 6:  https://jrsoftware.org/isdl.php
  - installer/redist/vc_redist.x64.exe
    Download: https://aka.ms/vs/17/release/vc_redist.x64.exe
  - dist/ConductorSBN/ populated by build.py (PyInstaller + python_env copy)

Called by build.py step 5. Pass dev=True to skip the vc_redist check.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT          = Path(__file__).parent.parent.resolve()
ISS_FILE      = ROOT / "installer" / "conductor_installer.iss"
REDIST        = ROOT / "installer" / "redist" / "VC_redist.x64.exe"
ISCC_DEFAULT  = Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe")


def find_iscc() -> Path | None:
    if ISCC_DEFAULT.exists():
        return ISCC_DEFAULT
    found = shutil.which("ISCC")
    return Path(found) if found else None


def compile_installer(dev: bool = False) -> None:
    if not dev and not REDIST.exists():
        print(
            f"\n[ERROR] vc_redist.x64.exe not found at:\n  {REDIST}\n\n"
            "  Download it from: https://aka.ms/vs/17/release/vc_redist.x64.exe\n"
            "  Place it at:      installer/redist/vc_redist.x64.exe\n\n"
            "  Use --dev to skip this check during development builds."
        )
        sys.exit(1)

    if not ISS_FILE.exists():
        print(f"\n[ERROR] ISS script not found: {ISS_FILE}")
        sys.exit(1)

    iscc = find_iscc()
    if iscc is None:
        print(
            "\n[ERROR] Inno Setup 6 not found.\n"
            "  Install it from: https://jrsoftware.org/isdl.php\n"
            "  Then re-run:     python build.py"
        )
        sys.exit(1)

    print(f"  ISCC:  {iscc}")
    print(f"  ISS:   {ISS_FILE}")
    result = subprocess.run([str(iscc), str(ISS_FILE)], cwd=str(ROOT))
    if result.returncode != 0:
        print(f"\n[ERROR] Inno Setup compilation failed (exit {result.returncode})")
        sys.exit(result.returncode)

    out = ROOT / "installer" / "Output" / "ConductorSBN_Setup.exe"
    if out.exists():
        size_mb = out.stat().st_size / 1_000_000
        print(f"\n  Installer: {out}  ({size_mb:.0f} MB)")
    else:
        print("\n  Installer compiled (output path may differ from expected).")


if __name__ == "__main__":
    compile_installer(dev="--dev" in sys.argv[1:])

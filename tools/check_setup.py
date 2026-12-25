"""
Report which ConductorSBN features will work on this PC.

    .venv\\Scripts\\python.exe tools\\check_setup.py

Exits 1 if something the main app needs is missing. YT->Stems is reported
separately because it depends on the optional python_env/ (setup_python_env.py).
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))


def main() -> int:
    from core.asset_manager import check_assets
    from core.dependency_manager import STEMS_DEPS, probe_python
    from core.python_env import get_bundled_python
    from gui_web import backend as b

    failed = []

    def report(label: str, ok: bool, hint: str = "", required: bool = True) -> None:
        print(f"  [{'OK' if ok else 'MISSING' if required else 'optional'}] {label}"
              + (f"  ->  {hint}" if hint and not ok else ""))
        if required and not ok:
            failed.append(label)

    pip_hint = "rerun setup.ps1"
    git_hint = "file missing from the clone, run: git restore ."

    print("Features")
    report("Stem mixer", b.MixerBackend.available(), pip_hint)
    report("Soundboard", b.SoundBackend.available(), pip_hint)
    report("Background music", b.MusicBackend.available(), pip_hint)
    report("Voice FX", b.VoiceFXBackend.available(), pip_hint)
    report("Hand gestures", b.GestureBackend.available(), pip_hint)
    report("Offline speech", b.SpeechBackend.available(), pip_hint)
    report("Discord voice", b.DiscordBackend.available(),
           "run: .venv\\Scripts\\python.exe setup_discord.py", required=False)

    print("Assets")
    for key, present in check_assets().items():
        report(key, present, git_hint)
    report("vosk model is complete", b.SpeechBackend.model_path() is not None, git_hint)
    report("hand_landmarker.task", (ROOT / "models/hand_landmarker.task").is_file(), git_hint)
    scenes = list((ROOT / "assets/music/scenes").glob("*/scene.json"))
    loadable = [s for s in scenes if any(
        (s.parent / stem["file"]).exists()
        for stem in json.loads(s.read_text(encoding="utf-8"))["stems"].values())]
    report(f"{len(loadable)} of {len(scenes)} music scenes have stems",
           bool(scenes) and len(loadable) == len(scenes), git_hint)

    print("YouTube -> Stems")
    python = get_bundled_python()
    probe = probe_python(python, [d.import_name for d in STEMS_DEPS]) if python else None
    missing = [k for k, ok in (probe or {"modules": {}})["modules"].items() if not ok]
    report(f"stems interpreter ({python})", bool(probe) and not missing,
           f"missing {', '.join(missing) or 'interpreter'}; run: "
           ".venv\\Scripts\\python.exe setup_python_env.py", required=False)

    print("\nReady." if not failed else f"\nNot ready: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)  # audio/hotkey libraries may leave threads running

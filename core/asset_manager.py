"""
ConductorSBN – Asset Manager

Handles checking and downloading large app assets that are NOT bundled with
the executable to keep the build size small.

Assets managed:
  • vosk-model-small-en-us-0.15  — speech recognition model (~68 MB)
  • sounds/                       — sound effects for the soundboard (~27 MB)
  • music/                        — background music library (~61 MB)

Assets are stored relative to the application root (same directory as the exe
when frozen, or the project root in development).

Download URLs
-------------
The vosk model is hosted publicly by alphacephei.com.
The sounds and music archives should be hosted as GitHub Release assets.
Update SOUNDS_DOWNLOAD_URL and MUSIC_DOWNLOAD_URL below to point at your
release archive URLs before distributing the application.
"""

from __future__ import annotations

import queue
import sys
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, NamedTuple


# ── Asset download URLs ────────────────────────────────────────────────────────

VOSK_MODEL_URL = (
    "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
)

# Replace with your actual GitHub release asset URLs before distributing.
# Example: "https://github.com/Artcapella/ConductorSBN/releases/download/v1.0/sounds.zip"
SOUNDS_DOWNLOAD_URL = ""
MUSIC_DOWNLOAD_URL  = ""


# ── Asset catalogue ────────────────────────────────────────────────────────────

class AssetSpec(NamedTuple):
    key:          str   # internal identifier
    label:        str   # human-readable name shown in UI
    description:  str   # short purpose description
    dest_dir:     str   # directory name under app root
    download_url: str   # URL to a .zip archive
    size_hint:    str   # approximate size string for UI display


APP_ASSETS: list[AssetSpec] = [
    AssetSpec(
        key="vosk_model",
        label="Vosk speech model",
        description="Required for voice keyword detection",
        dest_dir="vosk-model-small-en-us-0.15",
        download_url=VOSK_MODEL_URL,
        size_hint="~68 MB",
    ),
    AssetSpec(
        key="sounds",
        label="Sound effects",
        description="Sound effects used by the Soundboard",
        dest_dir="sounds",
        download_url=SOUNDS_DOWNLOAD_URL,
        size_hint="~27 MB",
    ),
    AssetSpec(
        key="music",
        label="Music library",
        description="Background music tracks",
        dest_dir="music",
        download_url=MUSIC_DOWNLOAD_URL,
        size_hint="~61 MB",
    ),
]


# ── App root resolution ────────────────────────────────────────────────────────

def get_app_root() -> Path:
    """
    Return the application's root directory.

    - Frozen (PyInstaller exe): the folder containing the .exe
      (sys._MEIPASS is the bundle temp dir, but assets live next to the exe
      in the COLLECT output; ``_pyinstaller_hook.py`` sets CWD to the bundle
      root at startup so Path.cwd() is reliable).
    - Development: the project root (two levels up from this file).
    """
    if getattr(sys, "frozen", False):
        return Path.cwd()
    # Development: core/asset_manager.py → project root
    return Path(__file__).parent.parent


# ── Asset presence checks ──────────────────────────────────────────────────────

def get_download_root() -> Path:
    """
    Where downloaded assets are written.

    Frozen installs live under Program Files, which a non-elevated app cannot
    write to, so downloads go to the user data dir (~/ConductorSBN — the same
    DATA_DIR the web server uses). In development this is the project root.
    """
    if getattr(sys, "frozen", False):
        return Path.home() / "ConductorSBN"
    return get_app_root()


def find_asset_dir(asset: AssetSpec) -> Path | None:
    """Return the first non-empty directory holding *asset*, or None."""
    roots = [get_download_root(), get_app_root()]
    try:
        # Installer-bundled copies live in {app}\ (exe dir or its parent)
        from core.python_env import app_base_dirs
        roots += [Path(p) for p in app_base_dirs()]
    except Exception:
        pass
    for root in dict.fromkeys(roots):  # de-dupe, keep order
        target = root / asset.dest_dir
        if target.is_dir() and any(target.iterdir()):
            return target
    return None


def is_asset_present(asset: AssetSpec) -> bool:
    """Return True if the asset directory exists and is non-empty."""
    return find_asset_dir(asset) is not None


def check_assets() -> dict[str, bool]:
    """Return ``{key: present}`` for every asset in APP_ASSETS."""
    return {a.key: is_asset_present(a) for a in APP_ASSETS}


def get_missing_assets() -> list[AssetSpec]:
    """Return assets that are absent and have a non-empty download URL."""
    return [
        a for a in APP_ASSETS
        if not is_asset_present(a) and a.download_url
    ]


# ── Downloader ─────────────────────────────────────────────────────────────────

def download_asset(
    asset: AssetSpec,
    done_callback: Callable[[bool], None] | None = None,
) -> threading.Thread:
    """
    Download *asset* in a background thread.

    The returned thread exposes a ``._log_queue`` (``queue.Queue[str | None]``).
    Strings are log lines; ``None`` is the end sentinel.

    Steps:
      1. Download the zip to a temporary file (streaming, with progress).
      2. Extract the zip into the app root.
         - If the zip contains a single top-level directory matching dest_dir,
           extract directly.
         - Otherwise extract into dest_dir directly.
      3. Delete the temp file.
    """
    log_q: queue.Queue[str | None] = queue.Queue()

    def _log(msg: str) -> None:
        for line in msg.splitlines():
            s = line.rstrip()
            if s:
                log_q.put(s)

    def _worker() -> None:
        success = False
        tmp_path: Path | None = None
        try:
            url = asset.download_url
            if not url:
                _log(f"✗ No download URL configured for '{asset.label}'.")
                _log("  Set the URL constant in core/asset_manager.py.")
                return

            dest_root = get_download_root()
            dest_root.mkdir(parents=True, exist_ok=True)
            dest_dir  = dest_root / asset.dest_dir

            _log(f"Downloading {asset.label} ({asset.size_hint})…")
            _log(f"  URL: {url}")

            # ── Stream download with progress ──────────────────────────
            with tempfile.NamedTemporaryFile(
                suffix=".zip", delete=False, dir=dest_root
            ) as tmp_f:
                tmp_path = Path(tmp_f.name)

            req = urllib.request.Request(url, headers={"User-Agent": "ConductorSBN/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                total = int(resp.headers.get("Content-Length", 0))
                downloaded = 0
                chunk_size = 65536  # 64 KB
                last_pct = -1

                with open(tmp_path, "wb") as out_f:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        if total:
                            pct = int(downloaded * 100 / total)
                            if pct != last_pct and pct % 5 == 0:
                                bar = ("█" * (pct // 5)).ljust(20, "░")
                                _log(f"  [{bar}] {pct}%")
                                last_pct = pct

            _log(f"  Download complete — extracting…")

            # ── Extract zip ────────────────────────────────────────────
            with zipfile.ZipFile(tmp_path, "r") as zf:
                # Detect if zip wraps everything in one top-level folder
                names = zf.namelist()
                top_dirs = {n.split("/")[0] for n in names if n}
                if len(top_dirs) == 1:
                    top = next(iter(top_dirs))
                    if top == asset.dest_dir:
                        # Zip already has the right folder name — extract to parent
                        zf.extractall(dest_root)
                    else:
                        # Different top-level name — extract into dest_dir
                        dest_dir.mkdir(parents=True, exist_ok=True)
                        for member in zf.infolist():
                            # Strip the top-level dir prefix
                            rel = "/".join(member.filename.split("/")[1:])
                            if not rel:
                                continue
                            out_path = dest_dir / rel
                            if member.filename.endswith("/"):
                                out_path.mkdir(parents=True, exist_ok=True)
                            else:
                                out_path.parent.mkdir(parents=True, exist_ok=True)
                                with zf.open(member) as src, open(out_path, "wb") as dst:
                                    dst.write(src.read())
                else:
                    # Multiple top-level entries — extract directly into dest_dir
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    zf.extractall(dest_dir)

            _log(f"✓ {asset.label} installed to: {dest_dir}")
            success = True

        except Exception as exc:
            _log(f"✗ Download failed: {exc}")
        finally:
            if tmp_path and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass
            log_q.put(None)
            if done_callback:
                done_callback(success)

    t = threading.Thread(target=_worker, daemon=True, name=f"asset-dl-{asset.key}")
    t._log_queue = log_q  # type: ignore[attr-defined]
    t.start()
    return t


def download_all_missing(
    done_callback: Callable[[bool], None] | None = None,
) -> list[threading.Thread]:
    """
    Download all missing assets in parallel.
    Returns a list of the started threads (each has ._log_queue).
    Calls done_callback(True) only after ALL threads finish successfully.
    """
    missing = get_missing_assets()
    if not missing:
        if done_callback:
            done_callback(True)
        return []

    results: dict[str, bool] = {}
    lock = threading.Lock()

    def _on_done(key: str, success: bool) -> None:
        with lock:
            results[key] = success
            if len(results) == len(missing):
                all_ok = all(results.values())
                if done_callback:
                    done_callback(all_ok)

    threads = []
    for asset in missing:
        t = download_asset(
            asset,
            done_callback=lambda ok, k=asset.key: _on_done(k, ok),
        )
        threads.append(t)
    return threads

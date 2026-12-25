"""
ConductorSBN – Dependency Manager

Handles runtime detection and automatic installation of optional Python packages.

Works in two contexts
---------------------
Normal (venv / dev):
    sys.executable points to the real Python interpreter, so we call
    ``pip install --upgrade <pkg>`` directly against it.

Frozen (PyInstaller .exe):
    sys.executable points to ConductorSBN.exe — it cannot run pip.
    We locate a *system* Python interpreter instead, then install packages
    with ``--target ~/.conductorsbn/packages/`` so they land in a
    user-writable directory that persists across runs.
    That directory is added to sys.path at startup (see _pyinstaller_hook.py)
    so the packages are importable immediately after install, without a restart.

If no Python interpreter can be found (user machine has no Python at all), the
banner tells the user to install Python 3 first and provides the URL.
"""

from __future__ import annotations

import importlib.util
import os
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable, NamedTuple


# ── Dependency catalogue ──────────────────────────────────────────────────────

class DepSpec(NamedTuple):
    import_name: str   # module name used in `import` / `find_spec`
    pip_name:    str   # package name passed to `pip install`
    description: str   # human-readable label shown in the UI


STEMS_DEPS: list[DepSpec] = [
    DepSpec("yt_dlp",     "yt-dlp",      "YouTube downloader"),
    DepSpec("soundfile",  "soundfile",   "Audio file I/O"),
    DepSpec("librosa",    "librosa",     "Audio analysis"),
    DepSpec("demucs",     "demucs",      "Stem separation"),
    # torch is listed explicitly so the dep-check banner correctly flags it as
    # missing when it hasn't been user-installed.  In the frozen exe, the bundled
    # packages contain demucs but NOT torch (too large to bundle), so
    # is_importable("demucs") can return True while torch is absent from user
    # packages.  Listing torch here ensures a missing torch is surfaced to the
    # user BEFORE the subprocess fails with a cryptic ModuleNotFoundError.
    #
    # Note: torchaudio >= 2.9 normally requires torchcodec for saving, but
    # torchcodec in turn requires FFmpeg shared-library DLLs (not just the CLI).
    # We work around this by patching torchaudio.save to use soundfile instead
    # (see _patch_torchaudio_save in yt_to_stems.py), so torchcodec is not needed.
    DepSpec("torch",      "torch",       "PyTorch (neural network runtime)"),
    # YouTube requires a JavaScript runtime + challenge-solver scripts; without
    # them yt-dlp's media requests are rejected with HTTP 403 Forbidden.
    DepSpec("yt_dlp_ejs", "yt-dlp-ejs",  "YouTube challenge solver"),
    DepSpec("deno",       "deno",        "JavaScript runtime for YouTube"),
]

FFMPEG_DEP = DepSpec("static_ffmpeg", "static-ffmpeg", "FFmpeg binaries (self-contained)")

# Packages that track YouTube's frequent changes and must be updatable at
# runtime. All are pure-Python or platform-neutral wheels, so they can safely
# be installed into a --target overlay that any Python 3 interpreter can use.
YTDLP_PACKAGES: list[str] = ["yt-dlp", "yt-dlp-ejs", "deno"]


def get_ytdlp_overlay_dir() -> Path:
    """
    Return the user-writable overlay holding runtime-updated yt-dlp packages.

    The bundled python_env/ lives under Program Files and is read-only for a
    non-elevated app, so "Update yt-dlp" installs here instead. The stems
    subprocess prepends this directory to sys.path (see yt_to_stems.py) so the
    newer copy shadows the one frozen into python_env at build time.
    """
    return Path.home() / ".conductorsbn" / "ytdlp"


_PROBE_SCRIPT = (
    "import importlib.util, json, sys\n"
    "if sys.argv[1]: sys.path.insert(0, sys.argv[1])\n"
    "mods = {n: importlib.util.find_spec(n) is not None for n in sys.argv[2:]}\n"
    "try:\n"
    "    import yt_dlp.version as v; ver = v.__version__\n"
    "except Exception:\n"
    "    ver = None\n"
    "print(json.dumps({'modules': mods, 'yt_dlp_version': ver}))\n"
)


def probe_python(
    python: str,
    import_names: list[str],
    env: dict | None = None,
    timeout: float = 30,
) -> dict | None:
    """
    Check which modules are importable by *python* (a separate interpreter).

    The frozen exe never contains yt-dlp/demucs/torch itself — they live in the
    bundled python_env/ that runs the stems subprocess — so in-process
    ``is_importable`` checks always report them missing. This asks the
    interpreter that will actually run the job.

    Returns ``{"modules": {name: bool}, "yt_dlp_version": str | None}`` or None
    if the interpreter could not be run.
    """
    overlay = get_ytdlp_overlay_dir()
    cmd = [python, "-c", _PROBE_SCRIPT,
           str(overlay) if overlay.is_dir() else "", *import_names]
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return None
    if r.returncode != 0:
        return None
    import json
    for line in reversed(r.stdout.splitlines()):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None


# ── User packages directory (frozen-mode install target) ─────────────────────

def get_user_packages_dir() -> Path:
    """
    Return the directory used as the ``pip install --target`` destination when
    running as a frozen exe.  Created on first use.

    Location: ``~/.conductorsbn/packages/``
    """
    d = Path.home() / ".conductorsbn" / "packages"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_user_packages_on_path() -> None:
    """
    Append the user packages directory to sys.path so that packages installed
    there are importable.  Safe to call multiple times (idempotent).

    We append (not insert at 0) so that packages already bundled in the frozen
    exe (numpy, scipy, etc.) take precedence over any copies pip may have
    installed here using a different Python version (e.g. cp311 wheels installed
    by the system Python while the exe embeds cp313).

    """
    pkg_dir = str(get_user_packages_dir())
    if pkg_dir not in sys.path:
        sys.path.append(pkg_dir)


# ── Python interpreter discovery ──────────────────────────────────────────────

def _is_store_python(path: str) -> bool:
    """
    Return True if *path* is a Windows Store Python stub.

    Store stubs live under %LOCALAPPDATA%\\Microsoft\\WindowsApps\\ and behave
    unreliably when spawned as subprocesses by non-Store apps: the stub's COM
    activation can silently load a *different* Python version's DLL (e.g. load
    python313.dll while the path says Python 3.11), causing every C-extension
    import to fail with "Module use of pythonXXX.dll conflicts".
    """
    norm = path.replace("/", "\\").lower()
    return "windowsapps" in norm


def find_system_python() -> str | None:
    """
    Locate a real (non-Windows-Store) Python 3 interpreter on the host machine.

    Search order:
      1. Saved path from a previous successful discovery
         (~/.conductorsbn/python_exe.txt) — guarantees pip + subprocess use
         the exact same interpreter.
      2. ``py -X.Y`` for versions 3.13 … 3.9 via the Windows py launcher.
      3. ``python`` / ``python3`` on PATH (Store stubs filtered out).
      4. Windows registry (PythonCore — real installers only, Store excluded).
      5. Well-known installation directories (C:\\PythonXX, Program Files\\...).

    Returns the absolute path to python.exe, or None if nothing is found.
    The chosen path is saved to disk so future calls return the same interpreter.
    """
    _saved_path_file = Path.home() / ".conductorsbn" / "python_exe.txt"

    # ── 0. Return previously saved path if it still exists ───────────────────
    if _saved_path_file.exists():
        saved = _saved_path_file.read_text().strip()
        if saved and os.path.isfile(saved) and not _is_store_python(saved):
            return saved
        # Stale / store path — delete and re-discover
        try:
            _saved_path_file.unlink()
        except OSError:
            pass

    def _probe(cmd: list[str]) -> str | None:
        """Run cmd + [-c 'print(sys.executable)'] and return the exe path."""
        try:
            r = subprocess.run(
                cmd + ["-c", "import sys; print(sys.executable)"],
                capture_output=True, text=True, timeout=8,
            )
            if r.returncode == 0:
                path = r.stdout.strip()
                if path and os.path.isfile(path) and not _is_store_python(path):
                    return path
        except Exception:
            pass
        return None

    result: str | None = None

    # ── 1. py launcher: try specific versions newest-first ───────────────────
    if not result:
        for ver in ("3.13", "3.12", "3.11", "3.10", "3.9"):
            result = _probe(["py", f"-{ver}"])
            if result:
                break

    # ── 2. py launcher unversioned ────────────────────────────────────────────
    if not result:
        result = _probe(["py", "-3"])

    # ── 3. PATH — skip Store stubs ────────────────────────────────────────────
    if not result:
        for candidate in (["python"], ["python3"]):
            result = _probe(candidate)
            if result:
                break

    # ── 4. Windows registry (real installers register here; Store does not) ──
    if not result and sys.platform == "win32":
        try:
            import winreg  # type: ignore
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for sub in (r"SOFTWARE\Python\PythonCore",
                            r"SOFTWARE\WOW6432Node\Python\PythonCore"):
                    try:
                        with winreg.OpenKey(hive, sub) as core_key:
                            versions: list[str] = []
                            n = 0
                            while True:
                                try:
                                    versions.append(winreg.EnumKey(core_key, n))
                                    n += 1
                                except OSError:
                                    break
                            for ver in sorted(versions, reverse=True):
                                try:
                                    with winreg.OpenKey(core_key, rf"{ver}\InstallPath") as ip:
                                        exe = winreg.QueryValueEx(ip, "ExecutablePath")[0]
                                        if os.path.isfile(exe) and not _is_store_python(exe):
                                            result = exe
                                            break
                                except OSError:
                                    pass
                        if result:
                            break
                    except OSError:
                        pass
                if result:
                    break
        except ImportError:
            pass

    # ── 5. Well-known installation paths ─────────────────────────────────────
    if not result and sys.platform == "win32":
        for ver in ("313", "312", "311", "310", "39"):
            for base in (
                rf"C:\Python{ver}\python.exe",
                rf"C:\Program Files\Python{ver}\python.exe",
                rf"C:\Program Files (x86)\Python{ver}\python.exe",
                os.path.expandvars(rf"%LOCALAPPDATA%\Programs\Python\Python{ver}\python.exe"),
            ):
                if os.path.isfile(base) and not _is_store_python(base):
                    result = base
                    break
            if result:
                break

    # ── Save for future calls ─────────────────────────────────────────────────
    if result:
        try:
            _saved_path_file.parent.mkdir(parents=True, exist_ok=True)
            _saved_path_file.write_text(result)
        except OSError:
            pass

    return result


def _get_python_for_pip() -> tuple[str | None, bool]:
    """
    Return ``(python_executable, is_frozen)`` where:

    * ``is_frozen`` is True when running inside a PyInstaller bundle
    * ``python_executable`` is the interpreter to use for pip

    When NOT frozen, sys.executable is a real Python interpreter and we use it
    directly.  When frozen, we prefer the bundled portable Python (python_env/)
    and fall back to find_system_python() if the bundled env is absent.
    """
    is_frozen = getattr(sys, "frozen", False)
    if not is_frozen:
        return sys.executable, False
    from core.python_env import get_bundled_python
    python = get_bundled_python()
    if python is None:
        python = find_system_python()
    return python, True


# ── Availability checks ───────────────────────────────────────────────────────

def is_importable(import_name: str) -> bool:
    """
    Return True if the module is importable from the current sys.path.

    This correctly detects packages installed into the user packages dir
    (``~/.conductorsbn/packages/``) as long as ``ensure_user_packages_on_path()``
    has been called first — which ``ensure_static_ffmpeg()`` and the
    PyInstaller runtime hook both do.
    """
    return importlib.util.find_spec(import_name) is not None


def has_system_ffmpeg() -> bool:
    """Return True if ffmpeg is already available on the system PATH."""
    return shutil.which("ffmpeg") is not None


def get_bundled_ffmpeg() -> tuple[Path, Path] | None:
    """
    Return (ffmpeg_path, ffprobe_path) if installer-bundled binaries exist.

    Frozen exe:  <exe_dir>/ffmpeg/  — derived from sys.executable at runtime,
                 which is the actual installation directory (Program Files etc.).
    Dev mode:    scan <project_root>/ then every <project_root>/dist/*/ subdir
                 so whichever PyInstaller output contains ffmpeg is found
                 without hardcoding the app name.
    """
    if getattr(sys, "frozen", False):
        # Exe dir first, then its parent — the native desktop exe lives in
        # {app}\web\ while ffmpeg\ is installed to {app}\.
        exe_dir = Path(sys.executable).parent
        candidates = [exe_dir, exe_dir.parent]
    else:
        root = Path(__file__).resolve().parent.parent
        candidates = [root]
        dist = root / "dist"
        if dist.is_dir():
            candidates.extend(sorted(dist.iterdir()))

    for base in candidates:
        ffmpeg  = base / "ffmpeg" / "ffmpeg.exe"
        ffprobe = base / "ffmpeg" / "ffprobe.exe"
        if ffmpeg.is_file() and ffprobe.is_file():
            return ffmpeg, ffprobe
    return None


def has_ffmpeg() -> bool:
    """
    Return True if a usable ffmpeg binary is available.

    Priority:
      1. Installer-bundled ffmpeg/ffprobe next to the exe (Program Files).
      2. System ffmpeg on PATH.
      3. static-ffmpeg package — only if the binary is actually executable.
         A file-existence check alone is not enough: antivirus (Avast, Defender)
         frequently quarantines unsigned ffmpeg.exe in AppData while leaving the
         file on disk, causing yt-dlp to fail silently.  Running ``ffmpeg -version``
         catches that case before it reaches yt-dlp.
    """
    if get_bundled_ffmpeg() is not None:
        return True
    if has_system_ffmpeg():
        return True
    try:
        from static_ffmpeg import run as sf_run  # type: ignore
        ffmpeg_path, _ = sf_run.get_platform_executables_or_raise()
        if Path(ffmpeg_path).is_file():
            subprocess.run(
                [ffmpeg_path, "-version"],
                capture_output=True,
                timeout=5,
                check=True,
            )
            return True
    except Exception:
        pass
    return False


def check_stems_deps() -> dict[str, bool]:
    """Return ``{key: available}`` for every YT→Stems dependency."""
    result: dict[str, bool] = {}
    for dep in STEMS_DEPS:
        result[dep.import_name] = is_importable(dep.import_name)
    result["_ffmpeg"] = has_ffmpeg()
    return result


def get_missing_stems_deps() -> list[DepSpec]:
    """Return DepSpec objects for packages that still need to be installed."""
    missing: list[DepSpec] = []
    for dep in STEMS_DEPS:
        if not is_importable(dep.import_name):
            missing.append(dep)
    if not has_ffmpeg():
        missing.append(FFMPEG_DEP)
    return missing


# ── Installer ─────────────────────────────────────────────────────────────────

def install_packages(
    pip_names: list[str],
    done_callback: Callable[[bool], None] | None = None,
) -> threading.Thread:
    """
    Install *pip_names* in a background thread.

    The returned thread exposes a ``._log_queue`` (``queue.Queue[str | None]``).
    Strings are log lines; ``None`` is the end sentinel.

    Frozen exe behaviour
    --------------------
    Packages are installed with ``--target ~/.conductorsbn/packages/`` using
    the system Python.  That directory is added to ``sys.path`` so packages
    become importable in the same session without a restart.

    Non-frozen behaviour
    --------------------
    Packages are installed into the running interpreter's site-packages with
    ``--upgrade``, identical to the previous behaviour.
    """
    log_q: queue.Queue[str | None] = queue.Queue()

    def _log(msg: str) -> None:
        for line in msg.splitlines():
            s = line.rstrip()
            if s:
                log_q.put(s)

    def _worker() -> None:
        success = False
        try:
            python, is_frozen = _get_python_for_pip()

            if python is None:
                _log(
                    "✗ No Python interpreter found on this machine.\n\n"
                    "  To use YT→Stems you need Python 3 installed separately:\n"
                    "    https://www.python.org/downloads/\n\n"
                    "  After installing Python, restart ConductorSBN and click\n"
                    "  'Install All' again."
                )
                return

            if is_frozen:
                target_dir = str(get_user_packages_dir())
                _log(f"Installing to:  {target_dir}")
                _log(f"Using Python:   {python}\n")
            else:
                target_dir = None
                _log(f"Installing via: {python}\n")

            for pkg in pip_names:
                _log(f"━━ pip install {pkg}")

                if is_frozen:
                    cmd = [
                        python, "-m", "pip", "install",
                        "--target", target_dir,
                        "--upgrade",
                        "--no-user",       # prevent pip.ini "user=true" conflicting with --target
                        "--prefer-binary",  # prefer pre-built wheels; avoids compiler errors on bare machines
                        pkg,
                    ]
                else:
                    cmd = [python, "-m", "pip", "install", "--upgrade", pkg]

                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                _resolver_notice_shown = False
                for line in proc.stdout.splitlines():
                    s = line.rstrip()
                    if not s:
                        continue
                    # pip labels its version-conflict notice "ERROR:" even when the
                    # install succeeds.  Reclassify it so users aren't alarmed.
                    if "dependency resolver does not currently take into account" in s:
                        if not _resolver_notice_shown:
                            _log("  (note: minor dependency version mismatch — safe to ignore)")
                            _resolver_notice_shown = True
                        continue
                    _log(f"  {s}")

                if proc.returncode != 0:
                    _log(
                        f"\n✗ pip install {pkg!r} failed (exit {proc.returncode}).\n"
                        "  Check your internet connection or try running as administrator."
                    )
                    return

                _log(f"✓ {pkg} installed\n")

            # Make newly installed packages importable immediately
            if is_frozen:
                ensure_user_packages_on_path()

            # Register static-ffmpeg paths in this process if it was just installed
            if "static-ffmpeg" in pip_names:
                try:
                    import importlib as _il
                    sfm = _il.import_module("static_ffmpeg")
                    sfm.add_paths()
                    _log("✓ ffmpeg binary path registered for this session")
                except Exception as exc:
                    _log(f"  (ffmpeg path note: {exc})")

            # Ensure the torchaudio sitecustomize patch is present so
            # newly-installed torchaudio is patched on the next subprocess run.
            ensure_torchaudio_patch()

            _log("\n✓  All dependencies installed — ready to go!")
            success = True

        except Exception as exc:
            _log(f"\n✗ Unexpected install error: {exc}")
        finally:
            log_q.put(None)
            if done_callback:
                done_callback(success)

    t = threading.Thread(target=_worker, daemon=True, name="dep-installer")
    t._log_queue = log_q  # type: ignore[attr-defined]
    t.start()
    return t


# ── Startup helpers ───────────────────────────────────────────────────────────

# sitecustomize.py content written into the user packages directory.
# Python automatically executes sitecustomize.py at interpreter startup when
# its directory appears on PYTHONPATH — which our demucs subprocess always has.
# This means the torchaudio patch is applied even in older frozen exe builds
# that run `python -m demucs` instead of the inline-script approach.
_TORCHAUDIO_SITECUSTOMIZE = """\
# Auto-generated by ConductorSBN — do not edit manually.
# Patches torchaudio.save to use soundfile instead of torchcodec.
# torchcodec requires FFmpeg shared-library DLLs that most Windows users lack;
# soundfile ships its own libsndfile so no external DLLs are needed.
try:
    import torchaudio as _ta
    if not getattr(getattr(_ta, "save", None), "__sf_patched__", False):
        import soundfile as _sf
        _ENC = {
            "PCM_F": "FLOAT",
            "PCM_S": {16: "PCM_16", 24: "PCM_24", 32: "PCM_32"},
            "PCM_U": {8: "PCM_U8"},
        }
        def _save(uri, src, sample_rate, channels_first=True,
                  encoding="PCM_S", bits_per_sample=16):
            a = src.detach().cpu().float().numpy()
            if channels_first:
                a = a.T
            enc = _ENC.get(encoding, "PCM_16")
            sub = enc.get(bits_per_sample, "PCM_16") if isinstance(enc, dict) else enc
            _sf.write(str(uri), a, sample_rate, subtype=sub)
        _save.__sf_patched__ = True
        _ta.save = _save
except Exception:
    pass
"""


def ensure_torchaudio_patch() -> None:
    """
    Write a sitecustomize.py into the user packages directory that patches
    torchaudio.save to use soundfile instead of torchcodec.

    sitecustomize.py is executed automatically by Python at startup whenever
    its containing directory is on PYTHONPATH.  The demucs subprocess always
    sets PYTHONPATH to include the user packages dir, so the patch is applied
    before demucs runs — regardless of which version of the frozen exe launched
    the subprocess.

    Safe to call on every startup (idempotent: no-op if already up-to-date).
    Preserves any pre-existing sitecustomize.py content that doesn't contain
    our patch marker.
    """
    patch_path = get_user_packages_dir() / "sitecustomize.py"
    marker = "__sf_patched__"
    try:
        try:
            existing = patch_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            existing = ""

        if marker in existing:
            return  # already present — nothing to do

        # Append our block (or write fresh if the file was empty/absent).
        new_content = (existing.rstrip("\n") + "\n\n" if existing.strip() else "") + _TORCHAUDIO_SITECUSTOMIZE
        patch_path.write_text(new_content, encoding="utf-8")
        print("[DependencyManager] torchaudio sitecustomize patch written.")
    except OSError as exc:
        print(f"[DependencyManager] Could not write torchaudio patch: {exc}")


def ensure_static_ffmpeg() -> None:
    """
    Register static-ffmpeg's bundled binary on PATH if system ffmpeg is absent.
    Also writes the torchaudio sitecustomize patch so the demucs subprocess
    never tries to load torchcodec DLLs.
    Call once at application startup.
    """
    # Always ensure the user packages dir is on sys.path first so we can see
    # anything installed there in a previous session.
    ensure_user_packages_on_path()

    # Apply the torchaudio patch to the user packages dir so every demucs
    # subprocess (old or new exe) skips torchcodec automatically.
    ensure_torchaudio_patch()

    if has_system_ffmpeg():
        return
    try:
        import static_ffmpeg  # type: ignore
        static_ffmpeg.add_paths()
        # Verify the binary is actually discoverable after add_paths().
        # If not, antivirus software (e.g. Avast) is likely blocking execution
        # of the unsigned ffmpeg.exe placed in the AppData packages directory.
        if not has_system_ffmpeg():
            try:
                pkg_dir = os.path.dirname(static_ffmpeg.__file__)
            except Exception:
                pkg_dir = str(get_user_packages_dir() / "static_ffmpeg")
            print(
                "[DependencyManager] WARNING: static_ffmpeg.add_paths() ran but "
                "ffmpeg is still not on PATH.\n"
                f"  Package location: {pkg_dir}\n"
                "  Most likely cause: antivirus software (e.g. Avast, Defender) is\n"
                "  blocking execution of ffmpeg.exe in your AppData folder.\n"
                "  Fix option 1 — Add an AV exclusion for:\n"
                f"    {get_user_packages_dir()}\n"
                "  Fix option 2 — Install system ffmpeg (trusted, AV-friendly):\n"
                "    winget install Gyan.FFmpeg\n"
                "  After either fix, restart the app."
            )
        else:
            print("[DependencyManager] static-ffmpeg paths registered.")
    except ImportError:
        pass  # not installed yet — the banner will prompt the user
    except Exception as exc:
        print(f"[DependencyManager] static-ffmpeg registration error: {exc}")

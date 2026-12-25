"""
ConductorSBN Web GUI — Flask server

Serves the React-based browser UI and exposes REST + SSE endpoints for the
backend features (primarily YT→Stems for now; mixer/gesture state is managed
inside the browser prototype layer).
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Paths — work correctly both in dev mode and frozen (PyInstaller)
# ---------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    _MEIPASS = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    STATIC_DIR = _MEIPASS / "gui_web" / "static"
    # ROOT is the directory containing the exe ({app}\web\ when installed)
    ROOT = Path(sys.executable).parent.resolve()
    # User-writable data must not go into Program Files
    DATA_DIR = Path.home() / "ConductorSBN"
    # Installer places core\ one level up from the web\ subdir ({app}\core\)
    CORE_DIR = ROOT.parent / "core"
    _SCENES_LIB_DIR = ROOT.parent / "assets" / "music" / "scenes"
else:
    STATIC_DIR = Path(__file__).parent / "static"
    ROOT = Path(__file__).parent.parent.resolve()
    DATA_DIR = ROOT
    CORE_DIR = ROOT / "core"
    _SCENES_LIB_DIR = ROOT / "assets" / "music" / "scenes"

STEMS_OUTPUT = DATA_DIR / "stems_output"

# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------
from flask import Flask, Response, jsonify, request, send_from_directory

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0  # no caching during dev


# ---------------------------------------------------------------------------
# Job model
# ---------------------------------------------------------------------------
class Job:
    def __init__(self, job_id: str, url: str, model: str,
                 device: str = "auto",
                 scene_json: bool = True,
                 keep_original: bool = False,
                 keep_silent: bool = False,
                 verbose: bool = True,
                 silence_threshold: float = -40.0,
                 threshold: float = 0.3,
                 output_dir_override: str = "") -> None:
        self.id = job_id
        self.url = url
        self.model = model
        self.device = device
        self.scene_json = scene_json
        self.keep_original = keep_original
        self.keep_silent = keep_silent
        self.verbose = verbose
        self.silence_threshold = silence_threshold
        self.threshold = threshold
        self.output_dir_override = output_dir_override
        self.started_at = datetime.utcnow()
        self.finished_at: Optional[datetime] = None
        self.status = "running"
        self.step = 0        # 0=fetch 1=decode 2=separate 3=export 4=done
        self.progress = 0.0  # 0.0–1.0
        self.message = ""
        self.stems: list[dict] = []
        self.output_dir = ""
        self.error = ""
        # Event log — list[(event_name, data_dict)]
        # Append-only; SSE clients stream from an index cursor.
        self._log: list[tuple[str, dict]] = []
        self._cond = threading.Condition()
        self.cancel_event = threading.Event()

    def push(self, event: str, data: dict) -> None:
        with self._cond:
            self._log.append((event, data))
            self._cond.notify_all()

    def stream_from(self, cursor: int):
        """Generator: yields (event, data) from cursor onward; stops on 'end'."""
        while True:
            with self._cond:
                while cursor >= len(self._log):
                    done = self.status in ("done", "error", "cancelled")
                    if done and cursor >= len(self._log):
                        return
                    self._cond.wait(timeout=15)
                if cursor < len(self._log):
                    ev, data = self._log[cursor]
                    cursor += 1
                    yield ev, data


# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------
_lock = threading.Lock()
_current_job: Optional[Job] = None
_recent_jobs: list[Job] = []
_MAX_RECENT = 20


def _get_current() -> Optional[Job]:
    with _lock:
        return _current_job


def _finish_job(job: Job) -> None:
    global _current_job, _recent_jobs
    with _lock:
        _current_job = None
        _recent_jobs.insert(0, job)
        if len(_recent_jobs) > _MAX_RECENT:
            _recent_jobs = _recent_jobs[:_MAX_RECENT]


# ---------------------------------------------------------------------------
# SSE helper
# ---------------------------------------------------------------------------
def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


# ---------------------------------------------------------------------------
# Event bus — push backend state to all SSE /api/events subscribers at 10 Hz
# ---------------------------------------------------------------------------

class _EventBus:
    _subs: list = []
    _lock = threading.Lock()
    _started = False

    @classmethod
    def subscribe(cls) -> "queue.Queue[str]":
        q: queue.Queue = queue.Queue(maxsize=128)
        with cls._lock:
            cls._subs.append(q)
        cls._ensure_started()
        return q

    @classmethod
    def unsubscribe(cls, q) -> None:
        with cls._lock:
            try:
                cls._subs.remove(q)
            except ValueError:
                pass

    @classmethod
    def publish(cls, event: str, data: dict) -> None:
        msg = _sse(event, data)
        with cls._lock:
            dead = set()
            for q in cls._subs:
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    dead.add(q)
            if dead:
                cls._subs = [q for q in cls._subs if q not in dead]

    @classmethod
    def _ensure_started(cls) -> None:
        with cls._lock:
            if cls._started:
                return
            cls._started = True
        # Register gesture event callback (fires on each detected gesture)
        try:
            from gui_web.backend import GestureBackend
            GestureBackend.add_gesture_cb(
                lambda ev: cls.publish(
                    "gesture_event",
                    ev if isinstance(ev, dict) else {"gesture": str(ev)},
                )
            )
        except Exception:
            pass
        # Register hotkey event callback (fires on each dispatched hotkey)
        try:
            from gui_web.backend import HotkeyBackend
            HotkeyBackend.add_hotkey_cb(
                lambda key: cls.publish("hotkey", {"key": key})
            )
        except Exception:
            pass
        # Speech recognition results (backend already triggered the sound)
        try:
            from gui_web.backend import SpeechBackend
            SpeechBackend.add_heard_cb(lambda ev: cls.publish("speech", ev))
        except Exception:
            pass
        threading.Thread(target=cls._sampler, daemon=True).start()

    @classmethod
    def _sampler(cls) -> None:
        """Poll all backend states every 100ms and publish to subscribers."""
        from gui_web.backend import (
            MixerBackend, VoiceFXBackend, GestureBackend, MusicBackend,
            DiscordBackend,
        )
        while True:
            time.sleep(0.1)
            try:
                cls.publish("mixer", MixerBackend.state())
            except Exception:
                pass
            try:
                cls.publish("voicefx", VoiceFXBackend.state())
            except Exception:
                pass
            try:
                cls.publish("gesture", GestureBackend.state())
            except Exception:
                pass
            try:
                cls.publish("music", MusicBackend.state())
            except Exception:
                pass
            try:
                cls.publish("discord", DiscordBackend.state())
            except Exception:
                pass
            try:
                from gui_web.backend import SpeechBackend
                cls.publish("speech_state", dict(SpeechBackend._status))
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Progress parser — maps subprocess stdout lines → (step, progress, message)
# ---------------------------------------------------------------------------
def _parse_line(line: str, job: Job) -> tuple[int, float, str]:
    s = line.strip()
    sl = s.lower()
    step, prog = job.step, job.progress

    if "downloading audio from" in sl:
        step, prog = 0, 0.02
    elif "[download]" in sl and "%" in sl:
        try:
            pct = float(sl.split("%")[0].split()[-1])
            step, prog = 0, 0.02 + (pct / 100) * 0.12
        except Exception:
            pass
    elif ("downloaded:" in sl or "title:" in sl) and step < 1:
        step, prog = 1, 0.16
    elif "separating stems" in sl and step < 2:
        step, prog = 2, 0.20
    elif ("using demucs" in sl or "running demucs" in sl
          or "demucs python api" in sl) and step < 2:
        step, prog = 2, 0.22
    elif "|" in sl and ("it/s" in sl or "s/it" in sl) and step == 2:
        # tqdm bar: "  45%|█  | 4.5/10.0 [00:18<00:22, 2.24s/it]"
        try:
            ratio_part = [x for x in sl.split("|") if "/" in x][0].split()[0]
            num, denom = ratio_part.split("/")
            ratio = float(num) / float(denom)
            prog = 0.22 + ratio * 0.60
        except Exception:
            pass
    elif "saved:" in sl and step <= 3:
        step, prog = 3, max(prog, 0.83)
    elif "normalizing" in sl:
        step, prog = 3, 0.88
    elif "pruning" in sl:
        step, prog = 3, 0.92
    elif "generated:" in sl:
        prog = max(prog, 0.95)
    elif "stem separation complete" in sl:
        step, prog = 4, 1.0

    return step, prog, s


# ---------------------------------------------------------------------------
# Job runner (background thread)
# ---------------------------------------------------------------------------
def _run_job(job: Job) -> None:
    job.push("status", {"status": "running", "step": 0, "progress": 0.0,
                         "message": "Starting…"})
    try:
        # Build output directory
        if job.output_dir_override:
            job.output_dir = job.output_dir_override
        else:
            safe = "".join(c if c.isalnum() else "_" for c in job.url[-30:]).strip("_")
            job.output_dir = str(STEMS_OUTPUT / f"{safe}_{job.id[:8]}")
        os.makedirs(job.output_dir, exist_ok=True)

        # Find a Python interpreter that has yt-dlp + demucs installed
        python = _find_python()
        if python is None:
            raise RuntimeError(
                "No suitable Python interpreter found.\n"
                "Re-install ConductorSBN or install Python 3 from https://www.python.org/"
            )

        script = str(CORE_DIR / "yt_to_stems.py")
        cmd = [
            python, script,
            job.url,
            "--output", job.output_dir,
            "--model",  job.model,
            "--device", job.device,
            "--silence-threshold", str(job.silence_threshold),
            "--threshold", str(job.threshold),
        ]
        if job.scene_json:
            cmd.append("--scene-json")
        if job.keep_original:
            cmd.append("--keep-original")
        if job.keep_silent:
            cmd.append("--no-prune")
        if job.verbose:
            cmd.append("--verbose")

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            env=_child_env(), cwd=str(Path.home()),
            creationflags=_NO_WINDOW,
        )

        for line in proc.stdout:
            if job.cancel_event.is_set():
                proc.terminate()
                proc.wait()
                raise RuntimeError("Cancelled by user.")

            step, prog, msg = _parse_line(line, job)
            job.step = step
            job.progress = prog
            job.message = msg
            job.push("progress", {
                "step": step,
                "progress": round(prog, 4),
                "message": msg,
                "log": line.rstrip(),
            })

        proc.wait()
        if proc.returncode != 0 and not job.cancel_event.is_set():
            raise RuntimeError(f"Process exited with code {proc.returncode}")

        if job.cancel_event.is_set():
            raise RuntimeError("Cancelled by user.")

        # Collect produced stems
        stems: list[dict] = []
        for wav in sorted(Path(job.output_dir).glob("*.wav")):
            size_mb = wav.stat().st_size / (1024 * 1024)
            stems.append({"id": wav.stem, "file": wav.name,
                           "size": f"{size_mb:.1f} MB"})
        job.stems = stems
        job.status = "done"
        job.progress = 1.0
        job.step = 4
        job.finished_at = datetime.utcnow()
        job.push("done", {"status": "done", "stems": stems,
                           "output_dir": job.output_dir})

    except Exception as exc:
        cancelled = job.cancel_event.is_set()
        job.status = "cancelled" if cancelled else "error"
        job.error = str(exc)
        job.finished_at = datetime.utcnow()
        ev = "cancelled" if cancelled else "error"
        job.push(ev, {"status": job.status, "error": str(exc)})

    finally:
        job.push("end", {})
        _finish_job(job)


# Keep child python.exe processes from flashing a console window when the
# parent is a windowed (no-console) PyInstaller exe.
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _child_env() -> dict:
    """Environment for python_env subprocesses (stems job, dep probe, pip)."""
    env = os.environ.copy()
    # Build PYTHONPATH so 'from core.xxx import' works in the subprocess.
    # CORE_DIR's parent first so local source always wins over installed
    # packages ({app}\ when frozen — the desktop exe itself lives in {app}\web\).
    # In frozen mode, also include _MEIPASS (PyInstaller bundle) as fallback
    # in case the installed {app}/core/ files are absent (belt-and-suspenders).
    py_paths = [str(CORE_DIR.parent)]
    meipass = getattr(sys, "_MEIPASS", "")
    if getattr(sys, "frozen", False) and meipass:
        py_paths.append(meipass)
    if env.get("PYTHONPATH"):
        py_paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(py_paths)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONNOUSERSITE"] = "1"

    # Strip frozen-exe dirs from PATH to avoid DLL conflicts
    dirty = {p.lower() for p in (meipass, os.path.dirname(sys.executable)) if p}
    env["PATH"] = os.pathsep.join(
        p for p in env.get("PATH", "").split(os.pathsep)
        if p.lower() not in dirty
    )

    # Reset DLL directory for child process (Windows / frozen only)
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        except Exception:
            pass
    return env


def _find_python() -> Optional[str]:
    """Return a Python interpreter that can run core/yt_to_stems.py."""
    # 1. Bundled portable environment (same strategy as core.yt_to_stems)
    try:
        sys.path.insert(0, str(ROOT))
        from core.python_env import get_bundled_python
        p = get_bundled_python()
        if p:
            return p
    except Exception:
        pass

    # 2. System Python (dev mode)
    try:
        from core.dependency_manager import find_system_python
        p = find_system_python()
        if p:
            return p
    except Exception:
        pass

    # 3. Current interpreter — dev only; in a frozen build sys.executable is
    #    the app exe itself, which cannot run scripts.
    if getattr(sys, "frozen", False):
        return None
    return sys.executable


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(str(STATIC_DIR), "index.html")


@app.route("/<path:filename>")
def static_file(filename: str):
    return send_from_directory(str(STATIC_DIR), filename)


# ── YT → Stems ──────────────────────────────────────────────────────────────

def _parse_job_body(body: dict, url: str) -> Job:
    """Build a Job from a request body dict."""
    return Job(
        job_id=str(uuid.uuid4()),
        url=url,
        model=body.get("model", "htdemucs_ft"),
        device=body.get("device", "auto"),
        scene_json=bool(body.get("scene_json", True)),
        keep_original=bool(body.get("keep_original", False)),
        keep_silent=bool(body.get("keep_silent", False)),
        verbose=bool(body.get("verbose", True)),
        silence_threshold=float(body.get("silence_threshold", -40.0)),
        threshold=float(body.get("threshold", 0.3)),
        output_dir_override=(body.get("output_dir") or "").strip(),
    )


@app.route("/api/yt/start", methods=["POST"])
def yt_start():
    global _current_job
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()

    if not url:
        return jsonify({"error": "url is required"}), 400
    if not (url.startswith("http://") or url.startswith("https://")):
        return jsonify({"error": "Invalid URL — must start with http(s)://"}), 400

    with _lock:
        if _current_job is not None:
            return jsonify({
                "error": "A job is already running",
                "job_id": _current_job.id,
            }), 409
        job = _parse_job_body(body, url)
        _current_job = job

    threading.Thread(target=_run_job, args=(job,), daemon=True).start()
    return jsonify({"job_id": job.id, "status": "started"})


# Batch: queue multiple URLs to run sequentially
_batch_queue: list[str] = []
_batch_opts: dict = {}
_batch_thread: Optional[threading.Thread] = None
_batch_lock = threading.Lock()
_batch_cancel = threading.Event()
_batch_status: dict = {"running": False, "total": 0, "done": 0, "current": "", "errors": []}


def _run_batch() -> None:
    global _batch_status, _current_job
    with _batch_lock:
        urls = list(_batch_queue)
        opts = dict(_batch_opts)
    _batch_status.update({"running": True, "total": len(urls), "done": 0, "errors": []})

    for url in urls:
        if _batch_cancel.is_set():
            break
        _batch_status["current"] = url

        # Wait for any running single job
        while True:
            with _lock:
                if _current_job is None:
                    break
            time.sleep(0.5)
        if _batch_cancel.is_set():
            break

        job = _parse_job_body(opts, url)
        with _lock:
            _current_job = job
        try:
            _run_job(job)
        except Exception as e:
            _batch_status["errors"].append({"url": url, "error": str(e)})
        _batch_status["done"] += 1

    _batch_status["running"] = False
    _batch_status["current"] = ""


@app.route("/api/yt/batch", methods=["POST"])
def yt_batch():
    global _batch_queue, _batch_opts, _batch_thread, _batch_cancel
    body = request.get_json(silent=True) or {}
    raw_urls = body.get("urls", [])
    if not raw_urls:
        return jsonify({"error": "urls list is required"}), 400

    urls = []
    for u in raw_urls:
        u = str(u).strip()
        if u and (u.startswith("http://") or u.startswith("https://")):
            urls.append(u)

    if not urls:
        return jsonify({"error": "No valid URLs provided"}), 400

    if _batch_status.get("running"):
        return jsonify({"error": "Batch already running"}), 409

    _batch_cancel.clear()
    _batch_queue = urls
    _batch_opts = {k: v for k, v in body.items() if k != "urls"}
    _batch_thread = threading.Thread(target=_run_batch, daemon=True)
    _batch_thread.start()
    return jsonify({"status": "started", "count": len(urls)})


@app.route("/api/yt/batch/cancel", methods=["POST"])
def yt_batch_cancel():
    _batch_cancel.set()
    cur = _get_current()
    if cur:
        cur.cancel_event.set()
    return jsonify({"status": "cancel_requested"})


@app.route("/api/yt/batch/status")
def yt_batch_status():
    return jsonify(_batch_status)


# Model manager
_DEMUCS_MODELS = [
    {"id": "htdemucs",     "description": "4-stem (vocals/drums/bass/other)",          "size": "~80 MB"},
    {"id": "htdemucs_ft",  "description": "4-stem fine-tuned — best quality",          "size": "~80 MB"},
    {"id": "htdemucs_6s",  "description": "6-stem (adds guitar + piano)",              "size": "~80 MB"},
    {"id": "mdx_extra_q",  "description": "MDX quantised — faster, slightly lower quality", "size": "~60 MB"},
]


def _model_cached(model_id: str) -> str:
    """Return 'cached', 'not_cached', or 'unknown'."""
    try:
        cache_dirs = []
        hf = os.environ.get("HF_HOME") or os.environ.get("HUGGINGFACE_HUB_CACHE")
        if hf:
            cache_dirs.append(Path(hf))
        cache_dirs.append(Path.home() / ".cache" / "huggingface" / "hub")
        cache_dirs.append(Path.home() / ".cache" / "torch" / "hub" / "checkpoints")
        for d in cache_dirs:
            if any(model_id in str(p) for p in d.rglob("*") if p.is_file()):
                return "cached"
        return "not_cached"
    except Exception:
        return "unknown"


@app.route("/api/yt/models")
def yt_models():
    models = []
    for m in _DEMUCS_MODELS:
        models.append({**m, "status": _model_cached(m["id"])})
    return jsonify(models)


_model_dl_jobs: dict[str, dict] = {}  # model_id → {status, log}


def _download_model(model_id: str) -> None:
    _model_dl_jobs[model_id] = {"status": "running", "log": ""}

    def _log(msg: str):
        _model_dl_jobs[model_id]["log"] += msg + "\n"

    try:
        python = _find_python()
        if python is None:
            raise RuntimeError("No Python interpreter found")
        script = (
            "import sys, subprocess\n"
            f"from demucs.pretrained import get_model\n"
            f"print('Downloading {model_id}...', flush=True)\n"
            f"get_model('{model_id}')\n"
            f"print('Done.', flush=True)\n"
        )
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        proc = subprocess.Popen(
            [python, "-c", script],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", env=env,
        )
        for line in proc.stdout:
            _log(line.rstrip())
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"Exit code {proc.returncode}")
        _model_dl_jobs[model_id]["status"] = "done"
    except Exception as exc:
        _model_dl_jobs[model_id]["status"] = "error"
        _model_dl_jobs[model_id]["log"] += f"\nERROR: {exc}"


@app.route("/api/yt/models/<model_id>/download", methods=["POST"])
def yt_model_download(model_id: str):
    valid = {m["id"] for m in _DEMUCS_MODELS}
    if model_id not in valid:
        return jsonify({"error": "unknown model"}), 400
    if _model_dl_jobs.get(model_id, {}).get("status") == "running":
        return jsonify({"status": "already_running"}), 409
    threading.Thread(target=_download_model, args=(model_id,), daemon=True).start()
    return jsonify({"status": "started", "model": model_id})


@app.route("/api/yt/models/<model_id>/status")
def yt_model_status(model_id: str):
    info = _model_dl_jobs.get(model_id, {"status": _model_cached(model_id), "log": ""})
    return jsonify(info)


# ── Setup ─────────────────────────────────────────────────────────────────────

_pkg_install_log: list[str] = []
_pkg_install_running = False
_asset_dl_state: dict[str, dict] = {}  # key → {running, log, done, error}


@app.route("/api/setup/status")
def setup_status():
    sys.path.insert(0, str(ROOT))
    try:
        from core.dependency_manager import (
            STEMS_DEPS, FFMPEG_DEP, has_ffmpeg,
            has_system_ffmpeg, get_bundled_ffmpeg,
        )
        from core.asset_manager import APP_ASSETS, is_asset_present

        # Ask the interpreter that actually runs YT→Stems — yt-dlp, demucs and
        # torch are never importable inside the frozen exe itself.
        python = _find_python()
        probe = _probe_stems_python(python)
        modules = (probe or {}).get("modules", {})

        packages = []
        for dep in STEMS_DEPS:
            packages.append({
                "import_name": dep.import_name,
                "pip_name":    dep.pip_name,
                "description": dep.description,
                "installed":   bool(modules.get(dep.import_name)),
            })
        ffmpeg_ok    = has_ffmpeg()
        ffmpeg_bundled = get_bundled_ffmpeg()
        bundled_dir  = str(ffmpeg_bundled[0].parent) if ffmpeg_bundled else ""
        packages.append({
            "import_name": "_ffmpeg",
            "pip_name":    FFMPEG_DEP.pip_name,
            "description": FFMPEG_DEP.description,
            "installed":   ffmpeg_ok,
        })

        assets = []
        for a in APP_ASSETS:
            assets.append({
                "key":         a.key,
                "label":       a.label,
                "description": a.description,
                "size_hint":   a.size_hint,
                "present":     is_asset_present(a),
                "has_url":     bool(a.download_url),
            })

        return jsonify({
            "packages":        packages,
            "assets":          assets,
            "ffmpeg_on_path":  has_system_ffmpeg(),
            "ffmpeg_bundled":  bool(ffmpeg_bundled),
            "ffmpeg_dir":      bundled_dir,
            "python_version":  sys.version.split()[0],
            "stems_python":    python or "",
            "stems_python_ok": probe is not None,
            "yt_dlp_version":  (probe or {}).get("yt_dlp_version") or "",
            "pkg_install_running": _pkg_install_running,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


_probe_cache: dict = {"key": None, "at": 0.0, "result": None}


def _probe_stems_python(python: Optional[str], max_age: float = 20.0) -> Optional[dict]:
    """Cached probe of the stems interpreter (spawning it takes ~1 s)."""
    if python is None:
        return None
    from core.dependency_manager import STEMS_DEPS, probe_python
    now = time.time()
    if (_probe_cache["key"] == python and _probe_cache["result"] is not None
            and now - _probe_cache["at"] < max_age):
        return _probe_cache["result"]
    result = probe_python(python, [d.import_name for d in STEMS_DEPS], env=_child_env())
    _probe_cache.update(key=python, at=now, result=result)
    return result


def _run_pip(python: str, args: list[str], log) -> bool:
    cmd = [python, "-m", "pip", "install", "--upgrade",
           "--no-warn-script-location", "--prefer-binary", *args]
    log("$ pip install --upgrade " + " ".join(args))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace",
                            env=_child_env(), creationflags=_NO_WINDOW)
    for line in proc.stdout:
        line = line.rstrip()
        if line and not line.startswith("[notice]"):
            log("  " + line)
    proc.wait()
    return proc.returncode == 0


def _do_install_packages() -> None:
    """Install missing stems packages and always refresh yt-dlp.

    yt-dlp must track YouTube's frequent changes, so it is upgraded on every
    run. In a frozen install python_env\\ sits under Program Files (read-only
    without elevation), so yt-dlp goes into the user-writable overlay from
    get_ytdlp_overlay_dir(), which yt_to_stems.py puts first on sys.path.
    """
    global _pkg_install_running, _pkg_install_log
    _pkg_install_running = True
    _pkg_install_log.clear()

    def log(msg: str):
        _pkg_install_log.append(msg)

    try:
        from core.dependency_manager import (
            STEMS_DEPS, YTDLP_PACKAGES, get_ytdlp_overlay_dir,
        )

        python = _find_python()
        if python is None:
            log("ERROR: No Python interpreter found for YT→Stems.")
            log("Re-install ConductorSBN — the bundled python_env\\ folder is missing.")
            return
        log(f"Using Python: {python}")

        probe = _probe_stems_python(python, max_age=0)
        if probe is None:
            log("ERROR: The YT→Stems Python interpreter failed to start.")
            return
        ytdlp_imports = {"yt_dlp", "yt_dlp_ejs", "deno"}
        missing = [d.pip_name for d in STEMS_DEPS
                   if d.import_name not in ytdlp_imports
                   and not probe["modules"].get(d.import_name)]

        ok = True
        if getattr(sys, "frozen", False):
            overlay = get_ytdlp_overlay_dir()
            overlay.mkdir(parents=True, exist_ok=True)
            log(f"Updating yt-dlp in {overlay}")
            ok = _run_pip(python, ["--target", str(overlay), "--no-deps",
                                   *YTDLP_PACKAGES], log)
        else:
            ok = _run_pip(python, ["yt-dlp[default]", "deno"], log)

        if missing:
            log(f"Installing missing packages: {', '.join(missing)}")
            if not _run_pip(python, missing, log):
                ok = False
                if getattr(sys, "frozen", False):
                    log("pip could not write to the bundled python_env\\ — "
                        "re-install ConductorSBN (run the installer as Administrator).")

        probe = _probe_stems_python(python, max_age=0)
        if probe and probe.get("yt_dlp_version"):
            log(f"yt-dlp version now: {probe['yt_dlp_version']}")
        log("Done." if ok else "Finished with errors — see log above.")
    except Exception as exc:
        log(f"ERROR: {exc}")
    finally:
        _pkg_install_running = False


@app.route("/api/setup/packages/install", methods=["POST"])
def setup_install_packages():
    global _pkg_install_log
    if _pkg_install_running:
        return jsonify({"error": "Install already running"}), 409
    _pkg_install_log = []
    threading.Thread(target=_do_install_packages, daemon=True).start()
    return jsonify({"status": "started"})


@app.route("/api/setup/packages/log")
def setup_packages_log():
    return jsonify({"running": _pkg_install_running, "log": list(_pkg_install_log)})


def _do_download_asset(key: str) -> None:
    try:
        from core.asset_manager import APP_ASSETS, download_asset, is_asset_present
        spec = next((a for a in APP_ASSETS if a.key == key), None)
        if spec is None:
            _asset_dl_state[key] = {"running": False, "log": "Unknown asset key.", "done": False, "error": True}
            return

        _asset_dl_state[key] = {"running": True, "log": "", "done": False, "error": False}

        def on_done(success: bool):
            _asset_dl_state[key]["done"] = True
            _asset_dl_state[key]["running"] = False
            _asset_dl_state[key]["error"] = not success

        t = download_asset(spec, done_callback=on_done)
        t.start()

        # Stream log queue into our state dict
        while t.is_alive() or not t._log_queue.empty():
            try:
                line = t._log_queue.get(timeout=0.5)
                if line is None:
                    break
                _asset_dl_state[key]["log"] += line + "\n"
            except Exception:
                pass

        t.join(timeout=5)
    except Exception as exc:
        _asset_dl_state[key] = {"running": False, "log": str(exc), "done": True, "error": True}


@app.route("/api/setup/asset/<key>/download", methods=["POST"])
def setup_asset_download(key: str):
    state = _asset_dl_state.get(key, {})
    if state.get("running"):
        return jsonify({"error": "Download already running"}), 409
    _asset_dl_state[key] = {"running": True, "log": "", "done": False, "error": False}
    threading.Thread(target=_do_download_asset, args=(key,), daemon=True).start()
    return jsonify({"status": "started", "key": key})


@app.route("/api/setup/asset/<key>/status")
def setup_asset_status(key: str):
    state = _asset_dl_state.get(key, {"running": False, "log": "", "done": False, "error": False})
    return jsonify(state)


@app.route("/api/yt/cancel", methods=["POST"])
def yt_cancel():
    cur = _get_current()
    if cur is None:
        return jsonify({"error": "No job running"}), 404
    cur.cancel_event.set()
    return jsonify({"status": "cancel_requested"})


@app.route("/api/yt/status")
def yt_status():
    """Server-Sent Events stream for a specific job (or the current job)."""
    job_id = request.args.get("job_id")

    # Locate the job
    job: Optional[Job] = None
    cur = _get_current()
    if cur and (job_id is None or cur.id == job_id):
        job = cur
    else:
        with _lock:
            for j in _recent_jobs:
                if j.id == job_id:
                    job = j
                    break

    if job is None:
        # No matching job — send a single "end" event and close
        def _empty():
            yield _sse("end", {})
        return Response(_empty(), content_type="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    def generate(j: Job):
        for ev, data in j.stream_from(0):
            yield _sse(ev, data)
            if ev == "end":
                break
        # keepalive in case generator drains before client disconnects
        yield ": keepalive\n\n"

    return Response(
        generate(job),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.route("/api/yt/jobs")
def yt_jobs():
    """List current + recent jobs (summary only — no log data)."""
    out: list[dict] = []
    cur = _get_current()
    if cur:
        out.append(_job_summary(cur))
    with _lock:
        for j in _recent_jobs[:_MAX_RECENT]:
            out.append(_job_summary(j))
    return jsonify(out)


def _job_summary(j: Job) -> dict:
    return {
        "id": j.id,
        "url": j.url,
        "model": j.model,
        "status": j.status,
        "step": j.step,
        "progress": round(j.progress, 4),
        "message": j.message,
        "stems_count": len(j.stems),
        "started_at": j.started_at.isoformat() + "Z",
        "finished_at": (j.finished_at.isoformat() + "Z") if j.finished_at else None,
        "error": j.error,
    }


# ── Health / info ────────────────────────────────────────────────────────────

@app.route("/api/status")
def api_status():
    cur = _get_current()
    return jsonify({
        "app": "ConductorSBN",
        "version": "2.0",
        "job_running": cur is not None,
        "current_job_id": cur.id if cur else None,
    })


# ── SSE event stream ─────────────────────────────────────────────────────────

@app.route("/api/events")
def api_events():
    """Server-Sent Events: publishes mixer, voicefx, gesture state at ~10 Hz."""
    q = _EventBus.subscribe()

    def generate():
        try:
            while True:
                try:
                    msg = q.get(timeout=15)
                    yield msg
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            _EventBus.unsubscribe(q)

    return Response(
        generate(),
        content_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Mixer ─────────────────────────────────────────────────────────────────────

@app.route("/api/mixer/state")
def mixer_state():
    from gui_web.backend import MixerBackend
    return jsonify(MixerBackend.state())


@app.route("/api/mixer/scenes")
def mixer_scenes():
    from gui_web.backend import MixerBackend
    sm = MixerBackend.scene_mgr()
    return jsonify(sm.get_scene_list() if sm else [])


@app.route("/api/mixer/start", methods=["POST"])
def mixer_start():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        m.start()
        return jsonify({"status": "started"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/stop", methods=["POST"])
def mixer_stop():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        m.stop()
        return jsonify({"status": "stopped"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/panic", methods=["POST"])
def mixer_panic():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        m.panic()
        return jsonify({"status": "panic"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/scene/<scene_id>", methods=["POST"])
def mixer_load_scene(scene_id: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    sm = MixerBackend.scene_mgr()
    if m is None or sm is None:
        return jsonify({"error": "mixer not available"}), 503
    path = sm.get_scene_path(scene_id)
    if path is None:
        return jsonify({"error": f"scene '{scene_id}' not found"}), 404
    try:
        threading.Thread(target=m.load_scene, args=(path,), daemon=True).start()
        return jsonify({"status": "loading", "scene": scene_id})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/stem/<stem_id>/nudge", methods=["POST"])
def mixer_stem_nudge(stem_id: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body  = request.get_json(silent=True) or {}
    delta = float(body.get("delta", 0.05))
    try:
        status  = m.get_stem_status()
        cur_vol = float(status.get(stem_id, {}).get("volume", 0.5))
        new_vol = max(0.0, min(1.0, cur_vol + delta))
        m.set_stem_volume(stem_id, new_vol)
        return jsonify({"status": "ok", "stem": stem_id, "volume": new_vol})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/stem/<stem_id>/vol", methods=["POST"])
def mixer_stem_vol(stem_id: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body = request.get_json(silent=True) or {}
    vol = max(0.0, min(1.0, float(body.get("volume", 0.8))))
    try:
        m.set_stem_volume(stem_id, vol)
        return jsonify({"status": "ok", "stem": stem_id, "volume": vol})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/stem/<stem_id>/mute", methods=["POST"])
def mixer_stem_mute(stem_id: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        m.toggle_stem(stem_id)
        return jsonify({"status": "ok", "stem": stem_id})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/stem/<stem_id>/solo", methods=["POST"])
def mixer_stem_solo(stem_id: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        status = m.get_stem_status()
        for sid, s in status.items():
            if sid != stem_id and not s.get("muted", False):
                m.toggle_stem(sid)
            elif sid == stem_id and s.get("muted", False):
                m.toggle_stem(sid)
        return jsonify({"status": "ok", "stem": stem_id, "mode": "solo"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/master", methods=["POST"])
def mixer_master():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body = request.get_json(silent=True) or {}
    vol = max(0.0, min(1.0, float(body.get("volume", 0.8))))
    try:
        m.set_master_volume(vol)
        return jsonify({"status": "ok", "master": vol})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/position")
def mixer_position():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"position": 0.0, "duration": 0.0, "ratio": 0.0})
    try:
        current, total = m.get_playback_position()
        ratio = (current / total) if total > 0 else 0.0
        return jsonify({"position": round(current, 2), "duration": round(total, 2), "ratio": round(ratio, 4)})
    except Exception:
        return jsonify({"position": 0.0, "duration": 0.0, "ratio": 0.0})


@app.route("/api/mixer/seek", methods=["POST"])
def mixer_seek():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body = request.get_json(silent=True) or {}
    if "ratio" in body:
        ratio = max(0.0, min(1.0, float(body["ratio"])))
        try:
            _, total = m.get_playback_position()
            pos = ratio * total
        except Exception:
            pos = 0.0
    else:
        pos = max(0.0, float(body.get("position", 0.0)))
    try:
        m.seek(pos)
        return jsonify({"status": "ok", "position": pos})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/intensity", methods=["POST"])
def mixer_intensity():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body = request.get_json(silent=True) or {}
    level = max(0, min(3, int(body.get("level", 0))))
    try:
        m.set_intensity(level)
        return jsonify({"status": "ok", "intensity": level})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Soundboard ────────────────────────────────────────────────────────────────

@app.route("/api/soundboard/pads")
def soundboard_pads():
    from gui_web.backend import SoundBackend
    return jsonify(SoundBackend.pads())


@app.route("/api/soundboard/trigger", methods=["POST"])
def soundboard_trigger():
    from gui_web.backend import SoundBackend
    body = request.get_json(silent=True) or {}
    key  = (body.get("key") or "").upper()
    name = (body.get("name") or "").strip()
    if not name:
        pads = SoundBackend.pads()
        pad  = pads.get(key)
        name = pad["name"] if pad else key.lower()
    ok = SoundBackend.trigger(name)
    return jsonify({"status": "ok" if ok else "not_found", "triggered": name})


# ── Speech (offline Vosk) ────────────────────────────────────────────────────

@app.route("/api/speech/state")
def speech_state():
    from gui_web.backend import SpeechBackend
    return jsonify(SpeechBackend.state())


@app.route("/api/speech/start", methods=["POST"])
def speech_start():
    from gui_web.backend import SpeechBackend
    return jsonify(SpeechBackend.start())


@app.route("/api/speech/stop", methods=["POST"])
def speech_stop():
    from gui_web.backend import SpeechBackend
    return jsonify(SpeechBackend.stop())


# ── Keywords ─────────────────────────────────────────────────────────────────

@app.route("/api/keywords")
def keywords_list():
    from gui_web.backend import SoundBackend
    return jsonify(SoundBackend.keywords())


@app.route("/api/keywords", methods=["POST"])
def keywords_add():
    from gui_web.backend import SoundBackend
    body   = request.get_json(silent=True) or {}
    phrase = (body.get("phrase") or "").strip()
    if not phrase:
        return jsonify({"error": "phrase required"}), 400
    cfg      = SoundBackend.sound_config()
    triggers = cfg.setdefault("sound_triggers", {})
    triggers[phrase] = {
        "file":   body.get("file", ""),
        "volume": float(body.get("volume", 0.5)),
    }
    SoundBackend.save_sound_config(cfg)
    return jsonify({"status": "added", "phrase": phrase}), 201


@app.route("/api/keywords/<path:phrase>", methods=["PUT"])
def keywords_update(phrase: str):
    from gui_web.backend import SoundBackend
    cfg      = SoundBackend.sound_config()
    triggers = cfg.get("sound_triggers", {})
    if phrase not in triggers:
        return jsonify({"error": "phrase not found"}), 404
    body     = request.get_json(silent=True) or {}
    existing = triggers[phrase]
    existing["file"]   = body.get("file",   existing.get("file",   ""))
    existing["volume"] = float(body.get("volume", existing.get("volume", 0.5)))
    SoundBackend.save_sound_config(cfg)
    return jsonify({"status": "updated", "phrase": phrase})


@app.route("/api/keywords/<path:phrase>", methods=["DELETE"])
def keywords_delete(phrase: str):
    from gui_web.backend import SoundBackend
    cfg      = SoundBackend.sound_config()
    triggers = cfg.get("sound_triggers", {})
    if phrase not in triggers:
        return jsonify({"error": "phrase not found"}), 404
    del triggers[phrase]
    SoundBackend.save_sound_config(cfg)
    return jsonify({"status": "deleted", "phrase": phrase})


# ── Voice FX ─────────────────────────────────────────────────────────────────

@app.route("/api/voicefx/state")
def voicefx_state():
    from gui_web.backend import VoiceFXBackend
    return jsonify(VoiceFXBackend.state())


@app.route("/api/voicefx/start", methods=["POST"])
def voicefx_start():
    from gui_web.backend import VoiceFXBackend
    p = VoiceFXBackend.get()
    if p is None:
        return jsonify({"error": "voicefx not available"}), 503
    try:
        p.start()
        return jsonify({"status": "started"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/voicefx/stop", methods=["POST"])
def voicefx_stop():
    from gui_web.backend import VoiceFXBackend
    p = VoiceFXBackend.get()
    if p is None:
        return jsonify({"error": "voicefx not available"}), 503
    try:
        p.stop()
        return jsonify({"status": "stopped"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/voicefx/preset", methods=["POST"])
def voicefx_preset():
    from gui_web.backend import VoiceFXBackend
    body = request.get_json(silent=True) or {}
    name = (body.get("preset") or "none").lower()
    ok   = VoiceFXBackend.set_preset(name)
    return jsonify({"status": "ok" if ok else "error", "preset": name})


@app.route("/api/voicefx/drywet", methods=["POST"])
def voicefx_drywet():
    from gui_web.backend import VoiceFXBackend
    p = VoiceFXBackend.get()
    if p is None:
        return jsonify({"error": "voicefx not available"}), 503
    body = request.get_json(silent=True) or {}
    val  = max(0.0, min(1.0, float(body.get("value", 0.7))))
    try:
        if hasattr(p, "set_dry_wet"):
            p.set_dry_wet(val)
        else:
            p._dry_wet = val
        return jsonify({"status": "ok", "dry_wet": val})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Gestures ─────────────────────────────────────────────────────────────────

@app.route("/api/gestures/state")
def gestures_state():
    from gui_web.backend import GestureBackend
    return jsonify(GestureBackend.state())


@app.route("/api/gestures/start", methods=["POST"])
def gestures_start():
    from gui_web.backend import GestureBackend
    det = GestureBackend.get()
    if det is None:
        return jsonify({"error": "gesture detection not available"}), 503
    try:
        det.start()
        return jsonify({"status": "started"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


_GESTURE_CONFIG_PATH = DATA_DIR / "config" / "gesture_web_config.yaml"

_DEFAULT_GESTURE_CONFIG = {
    "cooldown":     1.0,
    "sensitivity":  1.0,
    "deadzone":     3,
    "finger_hotkeys": {
        "thumb": "", "index": "", "middle": "", "ring": "", "pinky": "",
    },
    "finger_stems": {
        "thumb": "piano", "index": "bass", "middle": "drums",
        "ring": "guitar", "pinky": "synth",
    },
    "pause_hotkey": "",
    "action_hotkeys": {
        "volume_up":    "",
        "volume_down":  "",
        "intensity_up": "",
        "intensity_down": "",
        "panic":        "",
    },
    "gesture_bindings": {},
}


def _load_gesture_config() -> dict:
    try:
        import yaml
        if _GESTURE_CONFIG_PATH.exists():
            with open(str(_GESTURE_CONFIG_PATH), encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            # Merge with defaults so new keys always present
            merged = dict(_DEFAULT_GESTURE_CONFIG)
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k] = {**merged[k], **v}
                else:
                    merged[k] = v
            return merged
    except Exception:
        pass
    return dict(_DEFAULT_GESTURE_CONFIG)


def _save_gesture_config(cfg: dict) -> None:
    import yaml
    _GESTURE_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(str(_GESTURE_CONFIG_PATH), "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, default_flow_style=False, allow_unicode=True)


@app.route("/api/gestures/config")
def gestures_config_get():
    return jsonify(_load_gesture_config())


@app.route("/api/gestures/config", methods=["POST"])
def gestures_config_set():
    body = request.get_json(silent=True) or {}
    cfg = _load_gesture_config()
    for k, v in body.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k] = {**cfg[k], **v}
        else:
            cfg[k] = v
    _save_gesture_config(cfg)
    # Push updated hotkey assignments to the running listener immediately
    try:
        from gui_web.backend import HotkeyBackend
        hb = HotkeyBackend.get()
        if hb:
            hb.apply_config(cfg)
    except Exception:
        pass
    return jsonify(cfg)


@app.route("/api/gestures/stop", methods=["POST"])
def gestures_stop():
    from gui_web.backend import GestureBackend
    det = GestureBackend.get()
    if det is None:
        return jsonify({"error": "gesture detection not available"}), 503
    try:
        det.stop()
        return jsonify({"status": "stopped"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Background Music ──────────────────────────────────────────────────────────

@app.route("/api/music/state")
def music_state():
    from gui_web.backend import MusicBackend
    return jsonify(MusicBackend.state())


@app.route("/api/music/folder", methods=["POST"])
def music_folder():
    from gui_web.backend import MusicBackend
    body  = request.get_json(silent=True) or {}
    path  = (body.get("path") or "").strip()
    if not path:
        return jsonify({"error": "path required"}), 400
    lib = MusicBackend.load_folder(path)
    return jsonify({"status": "loaded", "library": lib, "count": len(lib)})


@app.route("/api/music/transport", methods=["POST"])
def music_transport():
    from gui_web.backend import MusicBackend
    body   = request.get_json(silent=True) or {}
    action = (body.get("action") or "").strip()
    index  = body.get("index")
    if index is not None:
        try:
            index = int(index)
        except (TypeError, ValueError):
            index = None
    result = MusicBackend.transport(action, index)
    return jsonify(result)


@app.route("/api/music/volume", methods=["POST"])
def music_volume():
    from gui_web.backend import MusicBackend
    body = request.get_json(silent=True) or {}
    vol  = max(0.0, min(1.0, float(body.get("volume", 0.7))))
    ok   = MusicBackend.set_volume(vol)
    return jsonify({"status": "ok" if ok else "unavailable", "volume": vol})


@app.route("/api/music/bind", methods=["POST"])
def music_bind():
    from gui_web.backend import MusicBackend
    body  = request.get_json(silent=True) or {}
    key   = body.get("key", "")
    index = body.get("index")
    if not key or index is None:
        return jsonify({"error": "key and index required"}), 400
    bm = MusicBackend.binding_mgr()
    if bm is None:
        return jsonify({"error": "music not available"}), 503
    bm.bind(str(key), int(index))
    return jsonify({"status": "bound", "key": key, "index": index,
                    "bindings": bm.get_all()})


@app.route("/api/music/bind/<path:key>", methods=["DELETE"])
def music_unbind(key: str):
    from gui_web.backend import MusicBackend
    bm = MusicBackend.binding_mgr()
    if bm is None:
        return jsonify({"error": "music not available"}), 503
    bm.unbind(key)
    return jsonify({"status": "unbound", "key": key, "bindings": bm.get_all()})


# ── Motifs ────────────────────────────────────────────────────────────────────

_MOTIF_CONFIG_PATH = DATA_DIR / "config" / "motif_stems.yaml"


def _resolve_scene_dir(motif: dict) -> str:
    """Absolute scene folder for a saved motif. If the saved path does not exist
    (e.g. it was saved on another PC), find the scene by id in the libraries."""
    from core.portable_paths import from_portable
    saved = from_portable(motif.get("scene_dir") or "", DATA_DIR)
    if saved and Path(saved).is_dir():
        return saved
    scene_id = motif.get("scene_id") or ""
    if scene_id:
        for base_dir in (_SCENES_LIB_DIR, STEMS_OUTPUT):
            if (base_dir / scene_id / "scene.json").exists():
                return str(base_dir / scene_id)
    return saved


def _load_motifs() -> list:
    try:
        import yaml
        if _MOTIF_CONFIG_PATH.exists():
            data = yaml.safe_load(_MOTIF_CONFIG_PATH.read_text(encoding="utf-8")) or {}
            return [{**m, "scene_dir": _resolve_scene_dir(m)}
                    for m in data.get("motif_stems") or []]
    except Exception:
        pass
    return []


def _save_motifs(motifs: list) -> None:
    import yaml
    from core.portable_paths import to_portable
    motifs = [{**m, "scene_dir": to_portable(m.get("scene_dir") or "", DATA_DIR)}
              for m in motifs]
    _MOTIF_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(str(_MOTIF_CONFIG_PATH), "w", encoding="utf-8") as f:
        yaml.safe_dump({"motif_stems": motifs}, f, default_flow_style=False, allow_unicode=True)


def _get_motif_scenes() -> list:
    """Scan library and stems_output/ for scene directories that have scene.json.
    Only scene.json-backed scenes are included because add_extra_stem requires it."""
    seen: set = set()
    scenes: list = []
    for base_dir in (_SCENES_LIB_DIR, STEMS_OUTPUT):
        if not base_dir.exists():
            continue
        for scene_dir in sorted(base_dir.iterdir()):
            if not scene_dir.is_dir():
                continue
            scene_json = scene_dir / "scene.json"
            if not scene_json.exists():
                continue
            if scene_dir.name in seen:
                continue
            seen.add(scene_dir.name)
            try:
                data = json.loads(scene_json.read_text(encoding="utf-8"))
                stems = list(data.get("stems", {}).keys())
                name = data.get("name", scene_dir.name.replace("_", " ").title())
                if stems:
                    scenes.append({
                        "id":    scene_dir.name,
                        "name":  name,
                        "path":  str(scene_dir),
                        "stems": stems,
                    })
            except Exception:
                pass
    return scenes


@app.route("/api/motifs")
def motifs_list():
    motifs = _load_motifs()
    indexed = [{**m, "idx": i} for i, m in enumerate(motifs)]
    return jsonify({"motifs": indexed, "scenes": _get_motif_scenes()})


@app.route("/api/motifs", methods=["POST"])
def motifs_add():
    body       = request.get_json(silent=True) or {}
    scene_id   = (body.get("scene_id")   or "").strip()
    scene_dir  = (body.get("scene_dir")  or "").strip()
    scene_name = (body.get("scene_name") or scene_id).strip()
    stem_id    = (body.get("stem_id")    or "").strip()
    if not scene_id or not stem_id:
        return jsonify({"error": "scene_id and stem_id required"}), 400
    motifs = _load_motifs()
    if any(m.get("scene_id") == scene_id and m.get("stem_id") == stem_id for m in motifs):
        return jsonify({"status": "exists", "motifs": [{**m, "idx": i} for i, m in enumerate(motifs)]})
    entry: dict = {"scene_id": scene_id, "scene_dir": scene_dir,
                   "scene_name": scene_name, "stem_id": stem_id}
    if body.get("display_name"):
        entry["display_name"] = body["display_name"].strip()
    motifs.append(entry)
    _save_motifs(motifs)
    return jsonify({"status": "added", "motifs": [{**m, "idx": i} for i, m in enumerate(motifs)]}), 201


@app.route("/api/motifs/<int:idx>", methods=["PATCH"])
def motifs_rename(idx: int):
    motifs = _load_motifs()
    if idx < 0 or idx >= len(motifs):
        return jsonify({"error": "invalid index"}), 404
    body = request.get_json(silent=True) or {}
    name = (body.get("display_name") or "").strip()
    if name:
        motifs[idx]["display_name"] = name
    else:
        motifs[idx].pop("display_name", None)
    _save_motifs(motifs)
    return jsonify({"status": "renamed", "motifs": [{**m, "idx": i} for i, m in enumerate(motifs)]})


@app.route("/api/motifs/<int:idx>", methods=["DELETE"])
def motifs_delete(idx: int):
    motifs = _load_motifs()
    if idx < 0 or idx >= len(motifs):
        return jsonify({"error": "invalid index"}), 404
    motifs.pop(idx)
    _save_motifs(motifs)
    return jsonify({"status": "deleted", "motifs": [{**m, "idx": i} for i, m in enumerate(motifs)]})


# ── Mixer extra stems ─────────────────────────────────────────────────────────

@app.route("/api/mixer/extra_stem", methods=["POST"])
def mixer_extra_stem_add():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body      = request.get_json(silent=True) or {}
    scene_dir = (body.get("scene_dir") or "").strip()
    stem_id   = (body.get("stem_id")   or "").strip()
    if not scene_dir or not stem_id:
        return jsonify({"error": "scene_dir and stem_id required"}), 400
    try:
        m.add_extra_stem(scene_dir, stem_id, volume=0.5)
        return jsonify({"status": "added"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/extra_stem/<path:key>", methods=["DELETE"])
def mixer_extra_stem_remove(key: str):
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    try:
        m.remove_extra_stem(key)
        return jsonify({"status": "removed"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Song / stems directory browsing ──────────────────────────────────────────

_stems_root: str = str(STEMS_OUTPUT)
_STEM_EXTENSIONS = {".wav", ".flac", ".ogg"}


def _list_songs(root_path: str) -> list[dict]:
    root = Path(root_path)
    songs: list[dict] = []
    if not root.exists():
        return songs
    for d in sorted(root.iterdir()):
        if not d.is_dir():
            continue
        stems = sorted({f.stem for f in d.iterdir()
                        if f.suffix.lower() in _STEM_EXTENSIONS})
        if not stems:
            continue
        songs.append({
            "id":    d.name,
            "name":  d.name.replace("_", " "),
            "path":  str(d),
            "stems": stems,
        })
    return songs


@app.route("/api/mixer/songs")
def mixer_songs():
    global _stems_root
    return jsonify({"path": _stems_root, "songs": _list_songs(_stems_root)})


@app.route("/api/mixer/songs/dir", methods=["POST"])
def mixer_songs_dir():
    global _stems_root
    body = request.get_json(silent=True) or {}
    path = (body.get("path") or "").strip()
    if path:
        _stems_root = path
    return jsonify({"path": _stems_root, "songs": _list_songs(_stems_root)})


@app.route("/api/mixer/load_path", methods=["POST"])
def mixer_load_path():
    from gui_web.backend import MixerBackend
    m = MixerBackend.get()
    if m is None:
        return jsonify({"error": "mixer not available"}), 503
    body = request.get_json(silent=True) or {}
    path = (body.get("path") or "").strip()
    if not path or not Path(path).is_dir():
        return jsonify({"error": "invalid path"}), 400
    autoplay = bool(body.get("autoplay", False))
    def _load_task():
        m.load_scene(path)
        if autoplay:
            try:
                m.start()
            except Exception:
                pass
    try:
        threading.Thread(target=_load_task, daemon=True).start()
        return jsonify({"status": "loading", "path": path})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/mixer/songs/<song_id>/rename", methods=["POST"])
def mixer_song_rename(song_id: str):
    import re
    global _stems_root
    body = request.get_json(silent=True) or {}
    new_name = (body.get("name") or "").strip()
    if not new_name:
        return jsonify({"error": "name required"}), 400
    root = Path(_stems_root)
    old_dir = root / song_id
    if not old_dir.is_dir():
        return jsonify({"error": "song not found"}), 404
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', new_name).strip().replace(' ', '_')
    if not safe_name:
        return jsonify({"error": "invalid name"}), 400
    new_dir = root / safe_name
    if new_dir.resolve() != old_dir.resolve() and new_dir.exists():
        return jsonify({"error": "a song with that name already exists"}), 409
    try:
        if new_dir.resolve() != old_dir.resolve():
            old_dir.rename(new_dir)
        return jsonify({
            "status": "renamed",
            "id":   safe_name,
            "name": safe_name.replace("_", " "),
            "path": str(new_dir),
            "songs": _list_songs(_stems_root),
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── VoiceFX device listing ────────────────────────────────────────────────────

@app.route("/api/voicefx/devices")
def voicefx_devices():
    try:
        import sounddevice as sd
        devs = sd.query_devices()
        inputs  = [{"index": i, "name": d["name"]}
                   for i, d in enumerate(devs) if d.get("max_input_channels", 0) > 0]
        outputs = [{"index": i, "name": d["name"]}
                   for i, d in enumerate(devs) if d.get("max_output_channels", 0) > 0]
        try:
            di = sd.query_devices(kind="input")
            do = sd.query_devices(kind="output")
            default_in  = di.get("name", "") if isinstance(di, dict) else ""
            default_out = do.get("name", "") if isinstance(do, dict) else ""
        except Exception:
            default_in = default_out = ""
        return jsonify({
            "inputs": inputs, "outputs": outputs,
            "default_input": default_in, "default_output": default_out,
        })
    except Exception as e:
        return jsonify({"inputs": [], "outputs": [], "error": str(e)})


# ── Gesture MJPEG stream ──────────────────────────────────────────────────────

@app.route("/api/gestures/stream")
def gestures_stream():
    from gui_web.backend import GestureBackend

    def generate():
        while True:
            fb = GestureBackend._last_frame_bytes
            if fb:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + fb + b"\r\n")
            time.sleep(0.04)

    return Response(
        generate(),
        content_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ── Soundboard pad save / delete ──────────────────────────────────────────────

@app.route("/api/soundboard/pads/<key>", methods=["PUT"])
def soundboard_pad_save(key: str):
    from gui_web.backend import SoundBackend
    key = key.upper()
    if not key.isalpha() or len(key) != 1:
        return jsonify({"error": "key must be a single letter A-Z"}), 400
    body   = request.get_json(silent=True) or {}
    name   = (body.get("name") or key).strip()
    file   = (body.get("file") or "").strip()
    volume = max(0.0, min(1.0, float(body.get("volume", 0.5))))
    cfg = SoundBackend.soundboard_config()
    if "bindings" not in cfg:
        cfg["bindings"] = {}
    cfg["bindings"][key.lower()] = {"name": name, "file": file, "volume": volume}
    import yaml
    sb_path = DATA_DIR / "config" / "soundboard_config.yaml"
    sb_path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(sb_path), "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, default_flow_style=False, allow_unicode=True)
    SoundBackend._sb_cfg = None
    return jsonify({"status": "ok", "key": key, "name": name})


# ── Native OS folder picker ───────────────────────────────────────────────────

@app.route("/api/browse/file")
def browse_file():
    """Open the OS native file-picker dialog; returns {"path": "..."} or 204."""
    start = request.args.get("start", "").strip()
    try:
        if sys.platform == "win32":
            env = os.environ.copy()
            env["START_PATH"] = start
            script = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$dlg = New-Object System.Windows.Forms.OpenFileDialog; "
                "$dlg.Filter = 'Audio files (*.wav;*.mp3;*.ogg;*.flac)|*.wav;*.mp3;*.ogg;*.flac|All files (*.*)|*.*'; "
                "$dlg.Title = 'Select audio file'; "
                "if ($env:START_PATH) { $dlg.InitialDirectory = $env:START_PATH }; "
                "$null = $dlg.ShowDialog(); "
                "Write-Output $dlg.FileName"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=60, env=env,
            )
            path = result.stdout.strip()
        else:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            path = filedialog.askopenfilename(
                initialdir=start or "/",
                title="Select audio file",
                filetypes=[("Audio files", "*.wav *.mp3 *.ogg *.flac"), ("All files", "*")],
            )
            root.destroy()
        if path:
            return jsonify({"path": path})
        return Response("", status=204)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/browse/folder")
def browse_folder():
    """Open the OS native folder-picker dialog; returns {"path": "..."} or 204."""
    start = request.args.get("start", "").strip()
    try:
        if sys.platform == "win32":
            env = os.environ.copy()
            env["START_PATH"] = start
            script = (
                "Add-Type -AssemblyName System.Windows.Forms; "
                "$dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
                "$dlg.SelectedPath = $env:START_PATH; "
                "$dlg.Description = 'Select stems folder'; "
                "$null = $dlg.ShowDialog(); "
                "Write-Output $dlg.SelectedPath"
            )
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=60, env=env,
            )
            folder = result.stdout.strip()
        else:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            folder = filedialog.askdirectory(initialdir=start or "/", title="Select stems folder")
            root.destroy()
        if folder:
            return jsonify({"path": folder})
        return Response("", status=204)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/soundboard/pads/<key>", methods=["DELETE"])
def soundboard_pad_delete(key: str):
    from gui_web.backend import SoundBackend
    key = key.upper()
    cfg      = SoundBackend.soundboard_config()
    bindings = cfg.get("bindings", {})
    removed  = False
    for k in [key, key.lower()]:
        if k in bindings:
            del bindings[k]
            removed = True
    if removed:
        cfg["bindings"] = bindings
        import yaml
        sb_path = DATA_DIR / "config" / "soundboard_config.yaml"
        with open(str(sb_path), "w", encoding="utf-8") as f:
            yaml.safe_dump(cfg, f, default_flow_style=False, allow_unicode=True)
        SoundBackend._sb_cfg = None
    return jsonify({"status": "ok", "key": key})


# ---------------------------------------------------------------------------
# Discord voice integration routes
# ---------------------------------------------------------------------------

@app.route("/api/discord/status")
def discord_status():
    from gui_web.backend import DiscordBackend
    return jsonify(DiscordBackend.state())


@app.route("/api/discord/targets")
def discord_targets():
    from gui_web.backend import DiscordBackend
    return jsonify(DiscordBackend.list_targets())


@app.route("/api/discord/connect", methods=["POST"])
def discord_connect():
    from gui_web.backend import DiscordBackend
    data = request.get_json(silent=True) or {}
    return jsonify(DiscordBackend.connect(token=data.get("token") or None))


@app.route("/api/discord/join", methods=["POST"])
def discord_join():
    from gui_web.backend import DiscordBackend
    data = request.get_json(silent=True) or {}
    try:
        guild_id   = int(data.get("guild_id",   0))
        channel_id = int(data.get("channel_id", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "guild_id and channel_id must be integers"}), 400
    if not guild_id or not channel_id:
        return jsonify({"error": "guild_id and channel_id are required"}), 400
    return jsonify(DiscordBackend.join(guild_id, channel_id))


@app.route("/api/discord/leave", methods=["POST"])
def discord_leave():
    from gui_web.backend import DiscordBackend
    return jsonify(DiscordBackend.leave())


# ── Start global hotkey listener when server module loads ─────────────────────
# Runs in a background thread so it doesn't block the first request.
# Ctrl+1-9 toggle mixer stems; Ctrl+arrows/space control volume/intensity/panic.
def _start_hotkey_backend() -> None:
    try:
        from gui_web.backend import HotkeyBackend
        hb = HotkeyBackend.get()
        if hb:
            hb.apply_config(_load_gesture_config())
    except Exception as e:
        print(f"[server] HotkeyBackend startup error: {e}")


import threading as _hotkey_thread
_hotkey_thread.Thread(target=_start_hotkey_backend, daemon=True).start()

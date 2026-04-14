"""
ConductorSBN – Demucs Model Manager

Utilities for checking whether model weights are cached locally and
triggering downloads. Demucs >= 4.0 fetches models from HuggingFace Hub
on first use; this module lets the GUI pre-fetch them with progress output.
"""

import os
import sys
import threading
from pathlib import Path


# ── Model catalogue ───────────────────────────────────────────────────────────

DEMUCS_MODELS: dict[str, dict] = {
    "htdemucs": {
        "description": "Default 4-stem (vocals, drums, bass, other) — fast",
        "stems": ["vocals", "drums", "bass", "other"],
        "size_hint": "~130 MB",
    },
    "htdemucs_ft": {
        "description": "Fine-tuned 4-stem — slower but better quality",
        "stems": ["vocals", "drums", "bass", "other"],
        "size_hint": "~520 MB",
    },
    "htdemucs_6s": {
        "description": "6-stem: adds guitar + piano tracks",
        "stems": ["vocals", "drums", "bass", "other", "guitar", "piano"],
        "size_hint": "~520 MB",
    },
    "mdx_extra_q": {
        "description": "Quantized MDX — smaller download, good quality",
        "stems": ["vocals", "drums", "bass", "other"],
        "size_hint": "~280 MB",
    },
}


# ── Cache-location helpers ────────────────────────────────────────────────────

def _hf_hub_dir() -> Path:
    """Return the HuggingFace Hub cache directory."""
    hf_home = os.environ.get("HF_HOME") or os.path.join(
        Path.home(), ".cache", "huggingface"
    )
    return Path(hf_home) / "hub"


def _torch_hub_dir() -> Path:
    """Return the Torch Hub cache directory."""
    torch_home = os.environ.get("TORCH_HOME") or os.path.join(
        Path.home(), ".cache", "torch"
    )
    return Path(torch_home) / "hub"


def is_model_cached(model_name: str) -> bool:
    """
    Heuristic check: return True if the model weights appear to be locally cached.

    Demucs >= 4.0 stores models under:
      ~/.cache/huggingface/hub/models--facebook--demucs/snapshots/<hash>/<model>.th

    Older versions may use the Torch Hub directory.
    Returns False (not cached) when uncertain rather than guessing True.
    """
    # HuggingFace Hub location (demucs >= 4.0)
    hf_model_dir = _hf_hub_dir() / "models--facebook--demucs"
    if hf_model_dir.exists():
        # Look for a .th or .yaml file named after the model anywhere under snapshots
        snapshots = hf_model_dir / "snapshots"
        if snapshots.exists():
            for hit in snapshots.rglob(f"{model_name}*"):
                if hit.is_file():
                    return True

    # Torch Hub location (older demucs / fallback)
    torch_hub = _torch_hub_dir()
    if torch_hub.exists():
        for hit in torch_hub.rglob(f"{model_name}*"):
            if hit.is_file() and hit.suffix in (".th", ".yaml", ".gz"):
                return True

    return False


# ── Download / verify ─────────────────────────────────────────────────────────

def download_model(
    model_name: str,
    log_callback=None,
    done_callback=None,
) -> threading.Thread:
    """
    Trigger a Demucs model download by instantiating a Separator (which causes
    the library to fetch weights from HuggingFace if not already present).

    Runs in a background thread so the GUI stays responsive.

    Args:
        model_name:    One of the keys in DEMUCS_MODELS.
        log_callback:  callable(str) — called with log lines on the *calling* thread
                       via a queue; thread-safe when paired with _pump_log_queue.
        done_callback: callable(success: bool, model_name: str) — called when
                       the thread finishes (still on the worker thread, so use
                       `root.after(0, ...)` inside if you need GUI updates).

    Returns the Thread object (already started).
    """
    import queue as _queue

    log_q: _queue.Queue[str | None] = _queue.Queue()

    def _worker():
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        writer = _QueueWriter(log_q)
        sys.stdout = writer
        sys.stderr = writer
        success = False
        try:
            try:
                import demucs.api  # noqa: F401
            except ImportError:
                log_q.put("ERROR: demucs is not installed.\n"
                          "Run:  pip install demucs")
                return

            log_q.put(f"Loading model '{model_name}' — downloading if needed…")
            try:
                sep = demucs.api.Separator(model=model_name)
                sources = list(sep.model.sources) if hasattr(sep, "model") else []
                log_q.put(
                    f"✓ Model '{model_name}' is ready.\n"
                    f"  Stems: {', '.join(sources) if sources else '(unknown)'}"
                )
                success = True
            except Exception as exc:
                log_q.put(f"✗ Failed to load/download '{model_name}':\n  {exc}")
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
            log_q.put(None)  # sentinel
            if done_callback:
                done_callback(success, model_name)

    def _pump(callback):
        """Drain the queue into log_callback until the sentinel arrives."""
        while True:
            try:
                item = log_q.get_nowait()
            except _queue.Empty:
                break
            if item is None:
                return  # done
            if callback:
                callback(item)
        # Schedule next pump via tkinter after() — caller provides this
        return log_q  # still live

    t = threading.Thread(target=_worker, daemon=True)
    t.start()

    # Return both the thread and the queue so the view can poll it
    t._log_queue = log_q  # type: ignore[attr-defined]
    return t


# ── Internal helpers ──────────────────────────────────────────────────────────

class _QueueWriter:
    """Redirect stdout/stderr to a queue so the worker thread can emit log lines."""

    def __init__(self, q):
        self._q = q
        self._buf = ""

    def write(self, text: str):
        self._buf += text
        # Flush line-by-line
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            stripped = line.rstrip()
            if stripped:
                self._q.put(stripped)

    def flush(self):
        if self._buf.strip():
            self._q.put(self._buf.rstrip())
            self._buf = ""

    def isatty(self):
        return False

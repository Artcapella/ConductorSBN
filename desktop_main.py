"""
ConductorSBN Desktop GUI — native window launcher

Renders the web GUI in a native OS window (no browser chrome) using pywebview,
which wraps the system WebView2/Edge runtime on Windows.

Run:    python desktop_main.py
Build:  python build.py --desktop
"""

import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).parent.resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------------------
# Port helpers
# ---------------------------------------------------------------------------

def _find_free_port(start: int = 7843, tries: int = 20) -> int:
    for port in range(start, start + tries):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            s.close()
            return port
        except OSError:
            continue
    raise RuntimeError(
        f"Could not bind to any port in range {start}–{start + tries - 1}."
    )


def _wait_for_server(host: str, port: int, timeout: float = 10.0) -> bool:
    """Poll until Flask is accepting connections, with a hard timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            s = socket.create_connection((host, port), timeout=0.2)
            s.close()
            return True
        except OSError:
            time.sleep(0.1)
    return False


# ---------------------------------------------------------------------------
# Python ↔ JavaScript API (exposed via window.pywebview.api)
# ---------------------------------------------------------------------------

class ConductorAPI:
    """
    Methods on this class are callable from JavaScript as:
        window.pywebview.api.method_name(arg1, arg2)
    All methods run in a background thread — no blocking UI operations.
    """

    def __init__(self, base_url: str) -> None:
        self._base = base_url
        self._popouts: dict = {}   # view_id → webview.Window

    def open_popout(self, view_id: str, title: str) -> None:
        """Open (or focus) a detached native window showing a single view."""
        import webview
        if view_id in self._popouts:
            try:
                self._popouts[view_id].bring_to_front()
                return
            except Exception:
                pass
        url = f"{self._base}?popout=1&view={view_id}"
        win = webview.create_window(
            f"ConductorSBN · {title}",
            url,
            width=1080,
            height=720,
            resizable=True,
        )
        self._popouts[view_id] = win

        def _on_closed() -> None:
            self._popouts.pop(view_id, None)

        win.events.closed += _on_closed

    def close_popout(self, view_id: str) -> None:
        """Close a detached view window from Python."""
        win = self._popouts.pop(view_id, None)
        if win:
            try:
                win.destroy()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Flask server (background thread)
# ---------------------------------------------------------------------------

def _start_flask(port: int) -> None:
    from gui_web.server import app
    app.run(
        host="127.0.0.1",
        port=port,
        debug=False,
        threaded=True,
        use_reloader=False,
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"

    try:
        from core.dependency_manager import ensure_static_ffmpeg
        ensure_static_ffmpeg()
    except Exception:
        pass

    print("=" * 56)
    print("  ConductorSBN  ·  Desktop (pywebview)  ·  v2.0")
    print("=" * 56)
    print(f"  Server : {url}")
    print("  Close the window to stop the application.")
    print("=" * 56)

    # Start Flask in a daemon thread — it dies automatically when the main
    # thread (pywebview event loop) exits.
    flask_thread = threading.Thread(target=_start_flask, args=(port,), daemon=True)
    flask_thread.start()

    # Wait until Flask is actually accepting connections before opening the
    # window, so the first page load doesn't get a connection-refused error.
    if not _wait_for_server("127.0.0.1", port, timeout=15.0):
        print("[ERROR] Flask server did not start within 15 seconds. Aborting.")
        sys.exit(1)

    import webview

    api = ConductorAPI(url)
    webview.create_window(
        "ConductorSBN",
        url,
        width=1440,
        height=900,
        resizable=True,
        js_api=api,
    )
    # webview.start() runs the OS event loop and blocks until all windows
    # are closed.  The daemon Flask thread then exits automatically.
    webview.start(debug=False)


if __name__ == "__main__":
    main()

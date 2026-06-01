"""
ConductorSBN Web GUI — launcher

Starts the local Flask server and opens the browser-based UI.
Run directly:   python web_main.py
Frozen exe:     ConductorSBNWeb.exe

The server binds to 127.0.0.1 only — it is never exposed on the LAN.
"""

import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path


def _find_free_port(start: int = 7842, tries: int = 20) -> int:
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


def _open_browser(url: str, delay: float = 1.2) -> None:
    def _open() -> None:
        time.sleep(delay)
        webbrowser.open(url)
    threading.Thread(target=_open, daemon=True).start()


def main() -> None:
    # Add project root to path so `from core.xxx import` works when frozen
    root = Path(__file__).parent.resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))

    # Mirror what the desktop GUI does at startup: put ~/.conductorsbn/packages/
    # on sys.path so is_importable() sees user-installed packages (torch, demucs, etc.)
    # and register static-ffmpeg's binary on PATH if present.
    try:
        from core.dependency_manager import ensure_static_ffmpeg
        ensure_static_ffmpeg()
    except Exception:
        pass

    port = _find_free_port()
    url = f"http://127.0.0.1:{port}"

    print("=" * 56)
    print("  ConductorSBN  ·  Web GUI  ·  v2.0")
    print("=" * 56)
    print(f"  Server : {url}")
    print("  Close this window to stop the server.")
    print("=" * 56)

    _open_browser(url)

    from gui_web.server import app
    # threaded=True so SSE streams don't block other requests
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True,
            use_reloader=False)


if __name__ == "__main__":
    main()

"""
TexturedFrame — a CTkFrame that tiles a background texture behind its widgets.

The texture is rendered into a tk.Label placed at z-order 0 inside the frame,
so CTK widgets added to `overlay` (which IS the frame) appear on top of it.

Usage:
    frame = TexturedFrame(parent, texture_path="assets/textures/foo.png",
                          bg_color="#1A1A1A", width=200)
    frame.pack(side="left", fill="y")

    # Place normal CTK widgets inside the overlay (the frame itself):
    overlay = frame.overlay
    ctk.CTkButton(overlay, text="Click").pack()
"""

import tkinter as tk
from pathlib import Path
from typing import Optional

try:
    from PIL import Image, ImageTk
    _HAS_PIL = True
except ImportError:
    _HAS_PIL = False

import customtkinter as ctk


class TexturedFrame(ctk.CTkFrame):
    """
    A CTkFrame that tiles a background texture image behind its children.

    `overlay` is an alias for `self` — callers add widgets directly to it.
    The texture is rendered into a tk.Label placed at z-order 0 so all
    subsequently-created grid/pack widgets appear on top.
    """

    _DEBOUNCE_PX = 8   # Skip retile if size changed by fewer pixels than this

    def __init__(
        self,
        parent,
        texture_path: Optional[str] = None,
        bg_color: str = "#1A1A1A",
        **kwargs,
    ):
        super().__init__(parent, fg_color=bg_color, bg_color=bg_color, **kwargs)

        self._bg_color   = bg_color
        self._tile_image: Optional[Image.Image] = None
        self._tile_photo = None   # kept alive to prevent GC
        self._last_size  = (-1, -1)
        self._retile_job = None   # pending after() job id

        # Load and cap tile image
        if texture_path and _HAS_PIL:
            p = Path(texture_path)
            if p.exists():
                try:
                    img = Image.open(p).convert("RGBA")
                    max_tile = 256
                    if img.width > max_tile or img.height > max_tile:
                        img.thumbnail((max_tile, max_tile), Image.LANCZOS)
                    self._tile_image = img
                except Exception as e:
                    print(f"[TexturedFrame] Could not load texture {p.name}: {e}")

        # Background label — placed at z-order 0 (below all grid/pack widgets).
        # All CTK widgets added later via grid() appear on top of it.
        self._bg_label = tk.Label(self, bd=0, highlightthickness=0, bg=bg_color)
        self._bg_label.place(x=0, y=0, relwidth=1, relheight=1)

        # `overlay` is self — callers use frame.overlay the same way they used
        # the old canvas.overlay, but now it's the frame itself.
        self.overlay = self

        self.bind("<Configure>", self._on_resize)

    # ── Resize / retile ───────────────────────────────────────────────────────

    def _on_resize(self, event):
        w, h = event.width, event.height
        if w < 2 or h < 2:
            return
        # Debounce: cancel any pending retile and reschedule 150 ms out.
        # During a window drag the timer keeps getting pushed back, so PIL
        # only runs once the user stops moving.
        if self._retile_job is not None:
            self.after_cancel(self._retile_job)
        self._retile_job = self.after(150, self._do_retile)

    def _do_retile(self):
        self._retile_job = None
        try:
            w = self.winfo_width()
            h = self.winfo_height()
        except Exception:
            return
        if w < 2 or h < 2:
            return

        lw, lh = self._last_size
        if abs(w - lw) < self._DEBOUNCE_PX and abs(h - lh) < self._DEBOUNCE_PX:
            return
        self._last_size = (w, h)

        if self._tile_image is None or not _HAS_PIL:
            return

        tw, th = self._tile_image.size
        tiled = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for x in range(0, w, tw):
            for y in range(0, h, th):
                tiled.paste(self._tile_image, (x, y))

        # Blend 45% texture over the solid bg_color
        bg = Image.new("RGB", (w, h), self._bg_color)
        tiled_rgb = Image.new("RGB", (w, h))
        tiled_rgb.paste(tiled, mask=tiled.split()[3])
        blended = Image.blend(bg, tiled_rgb, alpha=0.45)

        self._tile_photo = ImageTk.PhotoImage(blended)
        self._bg_label.configure(image=self._tile_photo)
        # Keep the background label below all other widgets
        self._bg_label.lower()

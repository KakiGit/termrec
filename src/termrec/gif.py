"""Frame composition helpers and ffmpeg GIF encoding."""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path
from typing import Protocol

from PIL import Image

from .cells import CellRenderer
from .frames import Capture


class FrameSource(Protocol):
    width: int
    height: int
    fps: int
    total: int

    def frame_bytes(self, index: int) -> bytes: ...


class BaseCompositor:
    """Render captured TUI frames at cell resolution with per-frame caching."""

    def __init__(self, capture: Capture):
        self.capture = capture
        self.frames = capture.frames
        self.fps = capture.fps
        self.cols, self.rows = capture.cols, capture.rows
        self.width, self.height = capture.width, capture.height
        self.marks = capture.marks
        self.total = capture.total
        self.cells = CellRenderer(capture.cell_w, capture.cell_h)
        self._last_index: int | None = None
        self._last_tui: Image.Image | None = None

    def base(self, index: int) -> Image.Image:
        if self._last_index == index and self._last_tui is not None:
            return self._last_tui.copy()
        tui = self.cells.render(self.frames[index], self.cols, self.rows)
        for layer in self.capture.image_layers:
            frame = layer.frame(index)
            if frame is None:
                continue
            xy = layer.pixel_rect(self.capture.cell_w, self.capture.cell_h)
            if layer.channels == 4:
                overlay = Image.fromarray(frame, "RGBA")
                tui.paste(overlay, xy, overlay)
            else:
                tui.paste(Image.fromarray(frame, "RGB"), xy)
        self._last_index = index
        self._last_tui = tui
        return tui.copy()

    def compose(self, index: int) -> Image.Image:
        return self.base(index)

    def frame_bytes(self, index: int) -> bytes:
        return self.compose(index).tobytes()


DITHER_MODES = ("none", "bayer", "heckbert", "floyd_steinberg", "atkinson")


def encode_gif(
    comp: FrameSource,
    out: Path,
    max_colors: int = 256,
    dither: str = "floyd_steinberg",
) -> None:
    if dither not in DITHER_MODES:
        raise ValueError(f"unsupported dither mode {dither!r}; choose from {', '.join(DITHER_MODES)}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg is required to encode the GIF")
    filters = (
        f"[0:v]split[a][b];"
        f"[a]palettegen=max_colors={max_colors}:stats_mode=full:reserve_transparent=0[p];"
        f"[b][p]paletteuse=dither={dither}:diff_mode=rectangle"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{comp.width}x{comp.height}",
        "-r",
        str(comp.fps),
        "-i",
        "-",
        "-filter_complex",
        filters,
        "-loop",
        "0",
        str(out),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for i in range(comp.total):
            proc.stdin.write(comp.frame_bytes(i))
    finally:
        proc.stdin.close()
    code = proc.wait()
    if code != 0:
        raise SystemExit(f"ffmpeg exited with status {code}")


def contact_sheet(
    paths: list[Path],
    out: Path,
    cols: int = 2,
    thumb_size: tuple[int, int] = (500, 210),
) -> None:
    """A downscaled QA sheet; full-resolution frames are saved alongside it."""
    thumbs = [Image.open(p).convert("RGB") for p in paths]
    tw, th = thumb_size
    rows = math.ceil(len(thumbs) / cols)
    pad = 8
    sheet = Image.new(
        "RGB",
        (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad),
        (36, 27, 56),
    )
    for i, thumb in enumerate(thumbs):
        thumb = thumb.resize((tw, th), Image.Resampling.LANCZOS)
        x = pad + (i % cols) * (tw + pad)
        y = pad + (i // cols) * (th + pad)
        sheet.paste(thumb, (x, y))
    sheet.save(out)

"""Load deterministic TUI frame captures.

Capture directory layout
------------------------
``frames.bin``
    Headerless array of cells, row-major per frame. Each cell is 13 bytes:
    ``ch: u32``, ``fg: u32`` (0xRRGGBB), ``bg: u32`` (0xRRGGBB), ``bold: u8``.
``manifest.json``
    ``{"fps", "cols", "rows", "cell_w", "cell_h", "frames", "marks"}`` where
    ``marks`` is a list of ``{"name", "frame"}`` beat markers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CELL_DTYPE = np.dtype([("ch", "<u4"), ("fg", "<u4"), ("bg", "<u4"), ("bold", "u1")])


@dataclass
class Capture:
    frames: np.ndarray
    fps: int
    cols: int
    rows: int
    cell_w: int
    cell_h: int
    marks: dict[str, int]

    @property
    def total(self) -> int:
        return len(self.frames)

    @property
    def width(self) -> int:
        return self.cols * self.cell_w

    @property
    def height(self) -> int:
        return self.rows * self.cell_h


def load_capture(frames_dir: Path) -> Capture:
    frames_dir = Path(frames_dir)
    manifest = json.loads((frames_dir / "manifest.json").read_text())
    fps, cols, rows = int(manifest["fps"]), int(manifest["cols"]), int(manifest["rows"])
    cell_w, cell_h = int(manifest["cell_w"]), int(manifest["cell_h"])
    total = int(manifest["frames"])
    raw = np.fromfile(frames_dir / "frames.bin", dtype=CELL_DTYPE)
    expected = total * rows * cols
    if raw.size != expected:
        raise ValueError(f"frames.bin has {raw.size} cells, expected {expected}")
    frames = raw.reshape(total, rows, cols)
    marks = {m["name"]: int(m["frame"]) for m in manifest.get("marks", [])}
    return Capture(frames, fps, cols, rows, cell_w, cell_h, marks)

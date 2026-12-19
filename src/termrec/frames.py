"""Load deterministic TUI frame captures.

Capture directory layout
------------------------
``frames.bin``
    Headerless array of cells, row-major per frame. Each cell is 13 bytes:
    ``ch: u32``, ``fg: u32`` (0xRRGGBB), ``bg: u32`` (0xRRGGBB), ``bold: u8``.
``manifest.json``
    ``{"fps", "cols", "rows", "cell_w", "cell_h", "frames", "marks"}`` where
    ``marks`` is a list of ``{"name", "frame"}`` beat markers.

    Optional native-resolution image layers (for Kitty/GPU scenes that are
    not representable as terminal cells) are declared in ``image_layers``::

        {"file": "scene.bin", "width": 1000, "height": 380,
         "channels": 3, "frames": 160, "start": 0,
         "col": 0, "row": 1, "cols": 100, "rows": 19}

    The raw frame stream is ``frames * height * width * channels`` bytes.
    Placement is in cell coordinates and must match the pixel rectangle
    exactly (no implicit resampling). Layers are composited over the cell
    layer in declaration order during their frame range.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CELL_DTYPE = np.dtype([("ch", "<u4"), ("fg", "<u4"), ("bg", "<u4"), ("bold", "u1")])


@dataclass
class ImageLayer:
    """A native-resolution pixel stream placed over a cell rectangle."""

    data: np.ndarray
    col: int
    row: int
    cols: int
    rows: int
    start: int
    channels: int

    def pixel_rect(self, cell_w: int, cell_h: int) -> tuple[int, int]:
        return self.col * cell_w, self.row * cell_h

    def frame(self, index: int) -> np.ndarray | None:
        offset = index - self.start
        if 0 <= offset < len(self.data):
            return np.asarray(self.data[offset])
        return None


@dataclass
class Capture:
    frames: np.ndarray
    fps: int
    cols: int
    rows: int
    cell_w: int
    cell_h: int
    marks: dict[str, int]
    image_layers: list[ImageLayer] = field(default_factory=list)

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
    layers = [
        _load_image_layer(frames_dir, entry, total, cols, rows, cell_w, cell_h)
        for entry in manifest.get("image_layers", [])
    ]
    return Capture(frames, fps, cols, rows, cell_w, cell_h, marks, layers)


def _load_image_layer(
    frames_dir: Path,
    entry: dict,
    total_frames: int,
    cols: int,
    rows: int,
    cell_w: int,
    cell_h: int,
) -> ImageLayer:
    name = str(entry["file"])
    width, height = int(entry["width"]), int(entry["height"])
    channels = int(entry.get("channels", 3))
    layer_frames = int(entry["frames"])
    start = int(entry.get("start", 0))
    col, row = int(entry["col"]), int(entry["row"])
    span_cols, span_rows = int(entry["cols"]), int(entry["rows"])
    if channels not in (3, 4):
        raise ValueError(f"image layer {name}: channels must be 3 or 4")
    if layer_frames <= 0 or width <= 0 or height <= 0:
        raise ValueError(f"image layer {name}: dimensions and frames must be positive")
    if span_cols <= 0 or span_rows <= 0:
        raise ValueError(f"image layer {name}: cell rectangle must be positive")
    if col < 0 or row < 0 or col + span_cols > cols or row + span_rows > rows:
        raise ValueError(
            f"image layer {name}: cell rectangle ({col},{row} {span_cols}x{span_rows}) "
            f"is outside the {cols}x{rows} capture grid"
        )
    if start < 0 or start + layer_frames > total_frames:
        raise ValueError(
            f"image layer {name}: frames {start}..{start + layer_frames} "
            f"fall outside the {total_frames}-frame capture"
        )
    expected_w, expected_h = span_cols * cell_w, span_rows * cell_h
    if width != expected_w or height != expected_h:
        raise ValueError(
            f"image layer {name}: {width}x{height} does not match its "
            f"{span_cols}x{span_rows} cell rectangle at {cell_w}x{cell_h} px/cell "
            f"({expected_w}x{expected_h}); provide native-resolution pixels"
        )
    path = frames_dir / name
    expected_bytes = layer_frames * height * width * channels
    actual_bytes = path.stat().st_size if path.exists() else -1
    if actual_bytes != expected_bytes:
        raise ValueError(
            f"image layer {name}: expected {expected_bytes} bytes "
            f"({layer_frames} frames of {width}x{height}x{channels}), got {actual_bytes}"
        )
    data = np.memmap(path, dtype=np.uint8, mode="r").reshape(
        layer_frames, height, width, channels
    )
    return ImageLayer(data, col, row, span_cols, span_rows, start, channels)

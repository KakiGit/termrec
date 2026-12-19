from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import termrec
from termrec.frames import CELL_DTYPE


def write_capture(directory: Path, *, frames: int = 2, cols: int = 4, rows: int = 2) -> None:
    dtype = CELL_DTYPE
    cells = np.zeros((frames, rows, cols), dtype=dtype)
    cells["ch"] = ord(" ")
    cells["bg"] = 0x102030
    cells["fg"] = 0xFFF8EB
    for index in range(frames):
        cells[index, 0, index % cols]["ch"] = ord("✦")
        cells[index, 0, index % cols]["fg"] = 0xFFD86B
        cells[index, 1, 0]["ch"] = 0x2580  # upper half block
        cells[index, 1, 0]["fg"] = 0xFF9EC4
        cells[index, 1, 0]["bg"] = 0x6ED2C0
    cells.tofile(directory / "frames.bin")
    manifest = {
        "fps": 25,
        "cols": cols,
        "rows": rows,
        "cell_w": 10,
        "cell_h": 20,
        "frames": frames,
        "marks": [{"name": "start", "frame": 0}],
    }
    (directory / "manifest.json").write_text(json.dumps(manifest))


class CaptureTests(unittest.TestCase):
    def test_load_and_render_capture(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir)
            capture = termrec.load_capture(frame_dir)
            self.assertEqual(capture.total, 2)
            self.assertEqual((capture.width, capture.height), (40, 40))
            self.assertEqual(capture.marks["start"], 0)

            comp = termrec.BaseCompositor(capture)
            image = comp.base(0)
            self.assertEqual(image.size, (40, 40))
            # The half-block cell keeps exact top/bottom colours.
            self.assertEqual(image.getpixel((2, 22)), (0xFF, 0x9E, 0xC4))
            self.assertEqual(image.getpixel((2, 38)), (0x6E, 0xD2, 0xC0))

    def test_quadrant_block_cells_are_lossless(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir)
            capture = termrec.load_capture(frame_dir)
            # Reuse the upper row cell as a diagonal quadrant block:
            # top-left + bottom-right = foreground, the other two = background.
            capture.frames[0, 0, 0]["ch"] = ord("▚")
            capture.frames[0, 0, 0]["fg"] = 0xFF9EC4
            capture.frames[0, 0, 0]["bg"] = 0x102030
            image = termrec.CellRenderer(10, 20).render(capture.frames[0], 4, 2)
            # Cell (0, 0) occupies x=0..9, y=0..19 with 5x10 quadrants.
            self.assertEqual(image.getpixel((2, 2)), (0xFF, 0x9E, 0xC4))
            self.assertEqual(image.getpixel((7, 2)), (0x10, 0x20, 0x30))
            self.assertEqual(image.getpixel((2, 12)), (0x10, 0x20, 0x30))
            self.assertEqual(image.getpixel((7, 12)), (0xFF, 0x9E, 0xC4))

    def test_rejects_truncated_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir)
            raw = np.fromfile(frame_dir / "frames.bin", dtype=CELL_DTYPE)
            raw[:-1].tofile(frame_dir / "frames.bin")
            with self.assertRaises(ValueError):
                termrec.load_capture(frame_dir)

    def test_ribbon_art_is_rendered(self) -> None:
        spec = termrec.RibbonSpec("Title", "Detail", (0xFF, 0xD8, 0x6B))
        art = termrec.render_ribbon(spec)
        self.assertGreater(art.image.width, 100)
        self.assertGreater(art.image.height, 40)


if __name__ == "__main__":
    unittest.main()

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

    def test_image_layer_composites_over_cell_rectangle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir, frames=3, cols=4, rows=2)
            layer = np.zeros((2, 20, 20, 3), dtype=np.uint8)
            layer[0] = (10, 20, 30)
            layer[1] = (40, 50, 60)
            layer.tofile(frame_dir / "scene.bin")
            manifest = json.loads((frame_dir / "manifest.json").read_text())
            manifest["image_layers"] = [
                {
                    "file": "scene.bin",
                    "width": 20,
                    "height": 20,
                    "channels": 3,
                    "frames": 2,
                    "start": 1,
                    "col": 1,
                    "row": 0,
                    "cols": 2,
                    "rows": 1,
                }
            ]
            (frame_dir / "manifest.json").write_text(json.dumps(manifest))

            capture = termrec.load_capture(frame_dir)
            self.assertEqual(len(capture.image_layers), 1)
            comp = termrec.BaseCompositor(capture)
            # Before the layer starts, the cell background shows through.
            self.assertEqual(comp.base(0).getpixel((15, 5)), (0x10, 0x20, 0x30))
            # During the layer's frame range it replaces that cell rectangle.
            self.assertEqual(comp.base(1).getpixel((10, 0)), (10, 20, 30))
            self.assertEqual(comp.base(1).getpixel((29, 19)), (10, 20, 30))
            self.assertEqual(comp.base(1).getpixel((9, 0)), (0x10, 0x20, 0x30))
            self.assertEqual(comp.base(2).getpixel((15, 5)), (40, 50, 60))

    def test_image_layer_alpha_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir, frames=2, cols=4, rows=2)
            layer = np.full((1, 20, 20, 4), 255, dtype=np.uint8)
            layer[0, :, :, :3] = (200, 100, 50)
            layer[0, :, :, 3] = 0  # fully transparent: cells stay visible
            layer.tofile(frame_dir / "overlay.bin")
            manifest = json.loads((frame_dir / "manifest.json").read_text())
            manifest["image_layers"] = [
                {
                    "file": "overlay.bin",
                    "width": 20,
                    "height": 20,
                    "channels": 4,
                    "frames": 1,
                    "col": 1,
                    "row": 0,
                    "cols": 2,
                    "rows": 1,
                }
            ]
            (frame_dir / "manifest.json").write_text(json.dumps(manifest))
            comp = termrec.BaseCompositor(termrec.load_capture(frame_dir))
            self.assertEqual(comp.base(0).getpixel((15, 5)), (0x10, 0x20, 0x30))

            # Wrong pixel size is rejected instead of silently resampling.
            manifest["image_layers"][0]["width"] = 10
            (frame_dir / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                termrec.load_capture(frame_dir)

    def test_ribbon_art_is_rendered(self) -> None:
        spec = termrec.RibbonSpec("Title", "Detail", (0xFF, 0xD8, 0x6B))
        art = termrec.render_ribbon(spec)
        self.assertGreater(art.image.width, 100)
        self.assertGreater(art.image.height, 40)

    def test_encode_gif_rejects_unknown_dither(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frame_dir = Path(tmp)
            write_capture(frame_dir)
            comp = termrec.BaseCompositor(termrec.load_capture(frame_dir))
            with self.assertRaises(ValueError):
                termrec.encode_gif(comp, frame_dir / "out.gif", dither="bogus")


if __name__ == "__main__":
    unittest.main()

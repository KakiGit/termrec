<h1 align="center">✦ termrec</h1>

<p align="center"><em>Turn deterministic terminal-cell captures into polished, looping GIFs.</em></p>

`termrec` renders frame captures from terminal UIs at a lossless cell resolution, adds crisp typography and animated chapter ribbons, and encodes clean looping GIFs with `ffmpeg`. It is the shared recorder toolkit behind [Termagotchi](https://github.com/KakiGit/Termagotchi) and [Termpire](https://github.com/KakiGit/Termpire).

## Install

Requires Python 3.10+, `ffmpeg` on `PATH`, and the bundled fonts' dependencies:

```sh
git clone https://github.com/KakiGit/termrec
python3 -m pip install -e ./termrec
```

## Capture format

A capture is a directory with two files:

- **`manifest.json`** — `fps`, `cols`, `rows`, `cell_w`, `cell_h`, `frames`, and `marks` (`[{"name", "frame"}]` beat markers).
- **`frames.bin`** — headerless cells in row-major order per frame. Each cell is 13 bytes: `ch: u32`, `fg: u32` (`0xRRGGBB`), `bg: u32` (`0xRRGGBB`), `bold: u8` (little-endian).
- **Optional `image_layers`** — native-resolution pixel streams drawn over cell rectangles (for Kitty/GPU scenes that cells cannot represent):

```json
"image_layers": [
  {"file": "scene.bin", "width": 1000, "height": 380, "channels": 3,
   "frames": 160, "start": 0, "col": 0, "row": 1, "cols": 100, "rows": 19}
]
```

  `scene.bin` holds `frames` raw RGB/RGBA frames. The pixel dimensions must match the declared cell rectangle at the capture cell size (no implicit resampling). termrec validates the stream, composites it into `BaseCompositor.base()`, previews, and GIF output automatically.

A 100 × 21 cell capture at 10 × 20 px per cell becomes a 1000 × 420 image.

## CLI

```sh
# Direct replay of a capture to a looping GIF
termrec render target/demo-frames -o demo.gif

# QA previews + contact sheet only
termrec render target/demo-frames --preview --preview-dir target/preview
```

## Python API

```python
from pathlib import Path
from termrec import BaseCompositor, RibbonSpec, draw_ribbon_frame, encode_gif, load_capture, make_schedule

capture = load_capture(Path("target/demo-frames"))

class MyCompositor(BaseCompositor):
    def __init__(self, capture):
        super().__init__(capture)
        self.schedule = make_schedule(
            [(capture.marks["start"], capture.marks["start"] + 30,
              RibbonSpec("Title", "Subtitle", (0xFF, 0xD8, 0x6B)))],
            capture.total,
        )

    def compose(self, index):
        image = self.base(index).convert("RGBA")
        for ribbon in self.schedule:
            draw_ribbon_frame(image, ribbon, index, hold_first_frame=True)
        return image.convert("RGB")

encode_gif(MyCompositor(capture), Path("demo.gif"))
```

### What's included

- **`CellRenderer`** — lossless half-block (`▀`) and HD 2×2 quadrant-block scenes plus JetBrains Mono with Noto symbol fallbacks; custom HUD glyphs for hearts, pips, and sparkles.
- **`load_capture` / `BaseCompositor`** — validated capture loading, native `ImageLayer` compositing, and cached frame rasterization.
- **`RibbonSpec` / `render_ribbon` / `make_schedule` / `draw_ribbon_frame`** — pre-rendered chapter pills with slide/fade timing.
- **`encode_gif`** — two-pass `ffmpeg` palette generation with configurable `dither` (`floyd_steinberg` by default for smooth gradients, or `none` for crisp, smaller pixel art), rectangle-diff frames, and infinite looping.
- **`contact_sheet`** — quick QA storyboards from preview frames.
- **Bundled fonts** — Pixelify Sans, JetBrains Mono, and Noto Sans Symbols/Symbols2 under the SIL Open Font License 1.1 (licenses sit next to each font).

Game-specific storyboards (what beats to capture, which ribbons to show, and outro cards) live with each game; `termrec` provides the shared rendering and encoding layer.

## Tests

```sh
python3 -m pip install -e . -r requirements.txt
python3 -m unittest discover -s tests -v
```

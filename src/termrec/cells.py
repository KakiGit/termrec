"""TUI cell rasterizer for termrec.

Half-block (`▀`) and quadrant-block cells become exact colour tiles so pixel
scenes stay lossless; all other glyphs use bundled JetBrains Mono and Noto
fallbacks.
"""

from __future__ import annotations

import math

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from .fonts import (
    MONO_FONT,
    SYM2_FONT,
    SYM_FONT,
    font_path,
    load_var,
)

# Quadrant-block masks match Termforge's HD 2×2 presenter: bit 0 is the
# top-left pixel, then top-right, bottom-left and bottom-right. Foreground
# paints the set bits, background paints the rest.
QUADRANT_GLYPHS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"
QUADRANT_MASKS = {
    ord(ch): mask for mask, ch in enumerate(QUADRANT_GLYPHS) if mask != 0
}


class CellRenderer:
    """Rasterize the game's 100x21 cell grid at 10x20 px per cell.

    Half-block and quadrant-block cells are drawn as exact rectangles, so the
    pixel scene is lossless. Everything else uses JetBrains Mono with symbol
    fallbacks.
    """

    SS = 2

    def __init__(self, cw: int, ch: int):
        self.cw = cw
        self.ch = ch
        self._cmap = {
            "mono": set(TTFont(font_path(MONO_FONT)).getBestCmap()),
            "sym2": set(TTFont(font_path(SYM2_FONT)).getBestCmap()),
            "sym": set(TTFont(font_path(SYM_FONT)).getBestCmap()),
        }
        ss = self.SS
        self._fonts = {
            ("mono", False): load_var(MONO_FONT, 14 * ss, 450),
            ("mono", True): load_var(MONO_FONT, 14 * ss, 760),
            # Symbol fonts need a larger optical size to sit beside 14px mono.
            ("sym2", False): load_var(SYM2_FONT, 17 * ss, 520),
            ("sym2", True): load_var(SYM2_FONT, 17 * ss, 620),
            ("sym", False): load_var(SYM_FONT, 19 * ss, 520),
            ("sym", True): load_var(SYM_FONT, 19 * ss, 600),
        }
        self._masks: dict[tuple[str, bool], Image.Image] = {}
        self._offsets = {
            "mono": (0, 0),
            "sym2": (0, -0.5),
            "sym": (0, 0),
        }
        # A few small glyphs read better when given a little extra optical size.
        self._scales = {
            "★": 1.06,
            "✿": 1.08,
            "☀": 1.24,
            "☾": 1.12,
            "♪": 1.34,
        }
        # Custom-drawn masks keep the HUD crisp: font glyphs for these tiny
        # shapes lose their thin strokes at 10x20 px.
        self._custom = set("●○♥♡✦")

    def _family(self, ch: str) -> str:
        cp = ord(ch)
        if cp in self._cmap["mono"]:
            return "mono"
        if cp in self._cmap["sym2"]:
            return "sym2"
        if cp in self._cmap["sym"]:
            return "sym"
        raise ValueError(f"no bundled font has a glyph for U+{cp:04X} {ch!r}")

    def _font_for(self, ch: str, bold: bool) -> ImageFont.FreeTypeFont:
        family = self._family(ch)
        scale = self._scales.get(ch, 1.0)
        if scale == 1.0:
            return self._fonts[(family, bold)]
        base_size = {"mono": 14.0, "sym2": 17.0, "sym": 19.0}[family]
        weight = {
            "mono": 760 if bold else 450,
            "sym2": 620 if bold else 520,
            "sym": 600 if bold else 520,
        }[family]
        key = (family, bold, round(base_size * scale * self.SS))
        if key not in self._fonts:
            filename = {"mono": MONO_FONT, "sym2": SYM2_FONT, "sym": SYM_FONT}[family]
            self._fonts[key] = load_var(filename, base_size * scale * self.SS, weight)  # type: ignore[index]
        return self._fonts[key]  # type: ignore[index]

    def _custom_mask(self, ch: str) -> Image.Image:
        ss = 4
        w, h = self.cw * ss, self.ch * ss
        tile = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(tile)
        cx, cy = w / 2, h / 2
        if ch in "●○":
            r = 3.05 * ss
            box = (cx - r, cy - r, cx + r, cy + r)
            if ch == "●":
                d.ellipse(box, fill=255)
            else:
                # 1.35px ring: readable and visually matched to the filled pip.
                d.ellipse(box, outline=255, width=round(1.35 * ss))
        elif ch in "♥♡":
            scale = 0.29 * ss

            def heart(radius_scale: float, dy: float) -> list[tuple[float, float]]:
                points = []
                for step in range(96):
                    t = 2.0 * math.pi * step / 96
                    x = 16.0 * math.sin(t) ** 3
                    y = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
                    points.append((cx + x * scale * radius_scale, cy + y * scale * radius_scale + dy * ss))
                return points

            d.polygon(heart(1.0, 0.55), fill=255)
            if ch == "♡":
                d.polygon(heart(0.58, 0.75), fill=0)
        elif ch == "✦":
            r = 4.4 * ss
            k = r * 0.27
            d.polygon(
                [
                    (cx, cy - r),
                    (cx + k, cy - k),
                    (cx + r, cy),
                    (cx + k, cy + k),
                    (cx, cy + r),
                    (cx - k, cy + k),
                    (cx - r, cy),
                    (cx - k, cy - k),
                ],
                fill=255,
            )
        return tile.resize((self.cw, self.ch), Image.Resampling.LANCZOS)

    def mask(self, ch: str, bold: bool) -> Image.Image:
        key = (ch, bold)
        if key in self._masks:
            return self._masks[key]
        if ch in self._custom:
            tile = self._custom_mask(ch)
        else:
            family = self._family(ch)
            font = self._font_for(ch, bold)
            ss = self.SS
            tile = Image.new("L", (self.cw * ss, self.ch * ss), 0)
            draw = ImageDraw.Draw(tile)
            ox, oy = self._offsets[family]
            draw.text(
                (self.cw * ss / 2 + ox * ss, self.ch * ss / 2 + oy * ss),
                ch,
                font=font,
                fill=255,
                anchor="mm",
            )
            tile = tile.resize((self.cw, self.ch), Image.Resampling.LANCZOS)
        self._masks[key] = tile
        return tile

    def render(self, frame: np.ndarray, cols: int, rows: int) -> Image.Image:
        cw, ch = self.cw, self.ch
        chs = frame["ch"].astype(np.uint32)
        fg = frame["fg"].astype(np.uint32)
        bg = frame["bg"].astype(np.uint32)

        # The speech-bubble tail is painted with `Canvas::put`, i.e. a Reset
        # background. A terminal shows the sky behind it; copy the neighbor
        # scene cell so the tail blends in instead of sitting on a black box.
        reset = bg == 0
        if reset.any():
            ys, xs = np.nonzero(reset)
            bg = bg.copy()
            fg = fg.copy()
            for y, x in zip(ys.tolist(), xs.tolist()):
                src = x - 1 if x > 0 else x + 1
                bg[y, x] = bg[y, src]
                fg[y, x] = bg[y, src]

        def rgb(vals: np.ndarray) -> np.ndarray:
            out = np.empty((*vals.shape, 3), dtype=np.uint8)
            out[..., 0] = (vals >> 16) & 0xFF
            out[..., 1] = (vals >> 8) & 0xFF
            out[..., 2] = vals & 0xFF
            return out

        fg_rgb = rgb(fg)
        bg_rgb = rgb(bg)
        masks = np.zeros(chs.shape, dtype=np.int16)
        for cp, mask in QUADRANT_MASKS.items():
            masks[chs == cp] = mask
        # Build the exact 2x2 colour tile for every cell, then assemble the
        # four quadrants row-major so both half- and quadrant-block captures
        # rasterize without any font anti-aliasing.
        quadrants = [
            np.where(((masks & (1 << bit)) != 0)[..., None], fg_rgb, bg_rgb)
            for bit in range(4)
        ]
        tl, tr, bl, br = quadrants
        left_w, right_w = cw // 2, cw - cw // 2
        top_h, bottom_h = ch // 2, ch - ch // 2

        def horizontal_pair(left: np.ndarray, right: np.ndarray) -> np.ndarray:
            left = np.repeat(left, left_w, axis=1).reshape(rows, cols, left_w, 3)
            right = np.repeat(right, right_w, axis=1).reshape(rows, cols, right_w, 3)
            return np.concatenate([left, right], axis=2).reshape(rows, cols * cw, 3)

        top_cells = horizontal_pair(tl, tr)
        bot_cells = horizontal_pair(bl, br)
        top = np.repeat(top_cells, top_h, axis=0).reshape(rows, top_h, cols * cw, 3)
        bot = np.repeat(bot_cells, bottom_h, axis=0).reshape(rows, bottom_h, cols * cw, 3)
        pixels = np.concatenate([top, bot], axis=1).reshape(rows * ch, cols * cw, 3)
        image = Image.fromarray(pixels, "RGB")
        draw_paste = image.paste
        for y in range(rows):
            row_ch = chs[y]
            row_bold = frame["bold"][y]
            for x in range(cols):
                cp = int(row_ch[x])
                if cp == 32 or cp in QUADRANT_MASKS:
                    continue
                c = chr(cp)
                m = self.mask(c, bool(row_bold[x]))
                r, g, b = (int(v) for v in fg_rgb[y, x])
                draw_paste((r, g, b), (x * cw, y * ch), m)
        return image


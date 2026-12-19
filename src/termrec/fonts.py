"""Bundled fonts and tracked text drawing helpers."""

from __future__ import annotations

from pathlib import Path

from PIL import ImageDraw, ImageFont

FONT_DIR = Path(__file__).resolve().parent / "fonts"
PIXEL_FONT = "PixelifySans.ttf"
MONO_FONT = "JetBrainsMono.ttf"
SYM2_FONT = "NotoSansSymbols2.ttf"
SYM_FONT = "NotoSansSymbols.ttf"


def font_path(name: str) -> Path:
    return FONT_DIR / name


def load_var(name: str, size: float, weight: float | None = None) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(font_path(name)), round(size))
    if weight is not None:
        try:
            font.set_variation_by_axes([weight])
        except OSError:
            pass
    return font


def load_static(name: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_path(name)), round(size))


def tracked_width(font: ImageFont.FreeTypeFont, text: str, tracking: float) -> float:
    return sum(font.getlength(c) for c in text) + tracking * max(0, len(text) - 1)


def draw_tracked(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    tracking: float,
) -> float:
    for c in text:
        draw.text((x, y), c, font=font, fill=fill, anchor="lm")
        x += font.getlength(c) + tracking
    return x


def draw_centered_tracked(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    tracking: float,
) -> None:
    width = tracked_width(font, text, tracking)
    draw_tracked(draw, cx - width / 2, y, text, font, fill, tracking)


def draw_sparkle(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    radius: float,
    color: tuple[int, ...],
) -> None:
    """A four-point pastel star with a plump center."""
    k = radius * 0.26
    points = [
        (cx, cy - radius),
        (cx + k, cy - k),
        (cx + radius, cy),
        (cx + k, cy + k),
        (cx, cy + radius),
        (cx - k, cy + k),
        (cx - radius, cy),
        (cx - k, cy - k),
    ]
    draw.polygon(points, fill=color)

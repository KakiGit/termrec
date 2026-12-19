"""Animated chapter ribbons and overlay drawing helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter

from .fonts import (
    MONO_FONT,
    PIXEL_FONT,
    draw_tracked,
    load_var,
    tracked_width,
)
from .palette import (
    CREAM,
    INK,
    NIGHT_BG,
    NIGHT_TEXT,
    PAPER,
    PLUM_VEIL,
    Color,
    mix,
)

ColorSpec = Color


@dataclass(frozen=True)
class RibbonSpec:
    title: str
    detail: str
    accent: tuple[int, int, int]
    dark: bool = False


@dataclass
class RibbonArt:
    image: Image.Image
    pad: int


def render_ribbon(spec: RibbonSpec) -> RibbonArt:
    """Pre-render a paper chapter pill at 2x, then downsample for crisp edges."""
    S = 2
    title_font = load_var(PIXEL_FONT, 22 * S, 700)
    detail_font = load_var(MONO_FONT, 10 * S, 660)
    detail = spec.detail.upper()
    track = 0.45 * S
    title_w = title_font.getlength(spec.title)
    detail_w = tracked_width(detail_font, detail, track)
    text_w = max(title_w, detail_w)

    pad_l, pad_r = 13 * S, 16 * S
    dot, dot_gap = 12 * S, 9 * S
    pill_w = int(math.ceil(pad_l + dot + dot_gap + text_w + pad_r))
    if pill_w % 2:
        pill_w += 1
    pill_h = 46 * S
    margin = 14 * S
    W, H = pill_w + margin * 2, pill_h + margin * 2

    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        (margin, margin + 4 * S, margin + pill_w, margin + pill_h + 4 * S),
        radius=13 * S,
        fill=(*PLUM_VEIL, 115),
    )
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(3.2 * S)))
    d = ImageDraw.Draw(canvas)
    x0, y0 = margin, margin
    x1, y1 = x0 + pill_w, y0 + pill_h
    bg = NIGHT_BG if spec.dark else PAPER
    border = spec.accent if spec.dark else mix(spec.accent, INK, 0.16)
    title_col = CREAM if spec.dark else INK
    detail_col = NIGHT_TEXT if spec.dark else (0x68, 0x58, 0x82)
    d.rounded_rectangle((x0, y0, x1, y1), radius=13 * S, fill=bg)
    d.rounded_rectangle((x0, y0, x1, y1), radius=13 * S, outline=border, width=2 * S)

    # Tiny pastel "gem" marker matching the stage color.
    gx0 = x0 + pad_l
    gy0 = y0 + (pill_h - dot) // 2
    d.rounded_rectangle(
        (gx0, gy0, gx0 + dot, gy0 + dot),
        radius=4 * S,
        fill=spec.accent,
        outline=mix(spec.accent, INK, 0.28),
        width=max(1, S),
    )
    d.rounded_rectangle(
        (gx0 + 2 * S, gy0 + 2 * S, gx0 + 5 * S, gy0 + 5 * S),
        radius=S,
        fill=mix(spec.accent, (255, 255, 255), 0.55),
    )

    tx = gx0 + dot + dot_gap
    # Optical vertical centers for the pixel display face + tiny mono detail.
    d.text((tx, y0 + pill_h * 0.335), spec.title, font=title_font, fill=title_col, anchor="lm")
    draw_tracked(d, tx, y0 + pill_h * 0.705, detail, detail_font, detail_col, track)

    final = canvas.resize((W // S, H // S), Image.Resampling.LANCZOS)
    return RibbonArt(final, margin // S)


@dataclass
class TimedRibbon:
    start: int
    end: int  # exclusive
    spec: RibbonSpec
    art: RibbonArt

    @property
    def length(self) -> int:
        return self.end - self.start


def make_schedule(
    raw: list[tuple[int, int, RibbonSpec]],
    frames: int,
    min_length: int = 0,
) -> list[TimedRibbon]:
    """Clip overlapping ribbon windows and pre-render their art."""
    raw.sort(key=lambda item: item[0])
    timed: list[TimedRibbon] = []
    for i, (a, b, spec) in enumerate(raw):
        if i + 1 < len(raw):
            b = min(b, raw[i + 1][0])
        b = min(frames, b)
        if b - a < min_length or b <= a:
            continue
        timed.append(TimedRibbon(a, b, spec, render_ribbon(spec)))
    return timed


def ease_out_cubic(p: float) -> float:
    p = min(1.0, max(0.0, p))
    return 1.0 - (1.0 - p) ** 3


def draw_ribbon_frame(
    image: Image.Image,
    ribbon: TimedRibbon,
    index: int,
    anchor: tuple[int, int] = (18, 50),
    hold_first_frame: bool = False,
) -> None:
    """Composite one ribbon's slide/fade onto an RGBA frame in place."""
    if not (ribbon.start <= index < ribbon.end):
        return
    local = index - ribbon.start
    length = ribbon.length
    in_frames = min(6, max(3, length // 4))
    out_frames = min(4, max(3, length // 6))
    if hold_first_frame and ribbon.start == 0 and local < in_frames:
        alpha, dx = 1.0, 0
    elif local < in_frames:
        p = ease_out_cubic((local + 1) / in_frames)
        alpha, dx = p, round(-14 * (1.0 - p))
    elif local >= length - 1 - out_frames:
        p = (length - 1 - local) / out_frames
        alpha, dx = p, round(6 * (1.0 - p))
    else:
        alpha, dx = 1.0, 0
    if alpha <= 0.01:
        return
    art = ribbon.art
    tile = art.image.copy()
    tile.putalpha(tile.getchannel("A").point(lambda v, a=alpha: round(v * a)))
    image.alpha_composite(tile, (anchor[0] - art.pad + dx, anchor[1] - art.pad))

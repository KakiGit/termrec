"""Termrec: deterministic terminal-cell captures to polished looping GIFs."""

from .cells import CellRenderer
from .frames import Capture, ImageLayer, load_capture
from .gif import BaseCompositor, contact_sheet, encode_gif
from .overlays import (
    RibbonArt,
    RibbonSpec,
    TimedRibbon,
    draw_ribbon_frame,
    ease_out_cubic,
    make_schedule,
    render_ribbon,
)

__all__ = [
    "BaseCompositor",
    "Capture",
    "ImageLayer",
    "CellRenderer",
    "RibbonArt",
    "RibbonSpec",
    "TimedRibbon",
    "contact_sheet",
    "draw_ribbon_frame",
    "ease_out_cubic",
    "encode_gif",
    "load_capture",
    "make_schedule",
    "render_ribbon",
]

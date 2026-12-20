"""Command-line interface for replaying captured terminal frames."""

from __future__ import annotations

import argparse
from pathlib import Path

from .frames import load_capture
from .gif import DITHER_MODES, BaseCompositor, contact_sheet, encode_gif


def render_command(args: argparse.Namespace) -> int:
    capture = load_capture(args.frames_dir)
    comp = BaseCompositor(capture)
    print(
        f"capture: {comp.total} frames at {comp.fps} fps "
        f"({comp.total / comp.fps:.2f}s), {comp.width}x{comp.height}"
    )
    if args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
        picks = [
            round(i * (comp.total - 1) / max(1, args.preview_frames - 1))
            for i in range(args.preview_frames)
        ]
        paths: list[Path] = []
        for n, index in enumerate(picks, 1):
            path = args.preview_dir / f"{n:02d}_{index:04d}.png"
            comp.compose(index).save(path)
            paths.append(path)
        contact_sheet(paths, args.preview_dir / "contact-sheet.png")
        print(f"previews: {len(paths)} frames + contact-sheet.png in {args.preview_dir}")
    if args.preview:
        return 0
    encode_gif(comp, args.out, args.max_colors, args.dither)
    size_mb = args.out.stat().st_size / (1024 * 1024)
    print(f"wrote {args.out} ({size_mb:.2f} MiB)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termrec",
        description="Turn a deterministic TUI frame capture (frames.bin + manifest.json) into a GIF.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    render = sub.add_parser("render", help="render a capture to a looping GIF")
    render.add_argument("frames_dir", type=Path)
    render.add_argument("-o", "--out", type=Path, default=Path("termrec.gif"))
    render.add_argument("--max-colors", type=int, default=256)
    render.add_argument("--dither", choices=DITHER_MODES, default="floyd_steinberg")
    render.add_argument("--preview-dir", type=Path)
    render.add_argument("--preview-frames", type=int, default=6)
    render.add_argument("--preview", action="store_true", help="save previews only; skip GIF encode")
    render.set_defaults(func=render_command)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))

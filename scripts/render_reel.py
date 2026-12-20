#!/usr/bin/env python3
"""Render a selected clip with FFmpeg; optionally crop and burn in SRT subtitles."""
from __future__ import annotations
import argparse
import shutil
import subprocess
from pathlib import Path


def escape_filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--subtitle", type=Path, default=None)
    parser.add_argument("--aspect", choices=["9:16", "1:1", "16:9", "original"], default="9:16")
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    args = parser.parse_args()
    source = args.video.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not source.is_file():
        parser.error(f"Video file not found: {source}")
    if args.end <= args.start or args.start < 0:
        parser.error("--end must be greater than --start, and --start cannot be negative.")
    if not shutil.which("ffmpeg"):
        parser.error("FFmpeg is required and must be available on PATH.")
    if args.subtitle and not args.subtitle.is_file():
        parser.error(f"Subtitle file not found: {args.subtitle}")
    dimensions = {"9:16": (args.width or 1080, args.height or 1920),
                  "1:1": (args.width or 1080, args.height or 1080),
                  "16:9": (args.width or 1920, args.height or 1080)}
    filters: list[str] = []
    if args.aspect != "original":
        width, height = dimensions[args.aspect]
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}")
    if args.subtitle:
        filters.append(f"subtitles='{escape_filter_path(args.subtitle)}'")
    output.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-y", "-ss", str(args.start), "-i", str(source),
               "-t", str(args.end - args.start)]
    if filters:
        command += ["-vf", ",".join(filters)]
    command += ["-c:v", "libx264", "-preset", "medium", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output)]
    subprocess.run(command, check=True)
    print(f"Rendered: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

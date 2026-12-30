#!/usr/bin/env python3
"""Standalone validator for rendered Hayula Video Studio MP4/WebM files.

Checks container readability, video stream presence, dimensions, duration,
H.264/yuv420p playback compatibility, and non-frozen frame motion.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a rendered MP4/WebM video file.")
    parser.add_argument("video", help="Path to MP4/WebM video")
    parser.add_argument("--width", type=int, help="Expected pixel width")
    parser.add_argument("--height", type=int, help="Expected pixel height")
    parser.add_argument("--min-duration", type=float, default=0.5)
    parser.add_argument("--contact-sheet", help="Optional path to save a 3x2 QA contact sheet PNG")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args(argv)

    video_path = Path(args.video).expanduser().resolve()
    if not video_path.is_file():
        out = {"valid": False, "issues": [f"File not found: {video_path}"]}
        print(json.dumps(out, ensure_ascii=False) if args.json else f"INVALID: {out['issues'][0]}")
        return 1

    try:
        from hayula.video_studio import verify_video

        sheet = Path(args.contact_sheet).expanduser().resolve() if args.contact_sheet else None
        result = verify_video(
            video_path,
            expected_width=args.width,
            expected_height=args.height,
            min_duration=args.min_duration,
            contact_sheet_out=sheet,
        )
    except Exception as exc:
        result = {"valid": False, "issues": [f"{type(exc).__name__}: {exc}"]}

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        status = "VALID" if result.get("valid") else "INVALID"
        print(f"{status}: {video_path.name}")
        for issue in result.get("issues") or []:
            print(f"  - {issue}")
    return 0 if result.get("valid") else 1


if __name__ == "__main__":
    sys.exit(main())

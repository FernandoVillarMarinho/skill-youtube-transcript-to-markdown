#!/usr/bin/env python3
"""
build_markdown.py — assemble a transcript Markdown file from JSON segments.

Use this in Path B (browser extraction) when you captured the raw segments
(e.g. via the clipboard) and want to build/write the .md from a shell, or to
re-format segments produced by extract_in_page.js.

Input JSON (stdin or --input file), either shape works:

    {
      "title": "Video Title",
      "videoId": "VIDEO_ID",
      "segments": [
        {"time": "0:00", "text": "..."},        # time as a string, OR
        {"start": 0.0,   "text": "..."}          # start in seconds
      ]
    }

Usage:
    python build_markdown.py --input segs.json --output /path/to/folder
    cat segs.json | python build_markdown.py --output .

Prints the path of the written .md file on success.
"""

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

INVALID_CHARS = re.compile(r'[/\\:*?"<>|]')


def to_seconds(seg):
    if "start" in seg and seg["start"] is not None:
        return float(seg["start"])
    t = str(seg.get("time", "0")).strip()
    parts = [int(p) for p in t.split(":")] if t else [0]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]


def fmt(seconds, long_form):
    total = int(seconds)
    h, m, s = total // 3600, (total % 3600) // 60, total % 60
    return f"[{h:02d}:{m:02d}:{s:02d}]" if long_form else f"[{m:02d}:{s:02d}]"


def sanitise_filename(title, max_len=100):
    name = INVALID_CHARS.sub("", title)
    name = re.sub(r"\s+", "-", name.strip())
    name = re.sub(r"-{2,}", "-", name).strip("-")
    return name[:max_len].rstrip("-") or "video"


def unique_path(directory, stem, suffix=".md"):
    candidate = directory / f"{stem}{suffix}"
    n = 1
    while candidate.exists():
        candidate = directory / f"{stem}-{n}{suffix}"
        n += 1
    return candidate


def build(data):
    title = data.get("title") or data.get("videoId") or "video"
    video_id = data.get("videoId") or data.get("video_id") or ""
    segments = data.get("segments") or []
    secs = [to_seconds(s) for s in segments]
    long_form = (max(secs) if secs else 0) >= 3600
    lines = [
        f"# {title}",
        "",
        f"**URL:** https://www.youtube.com/watch?v={video_id}",
        f"**Video ID:** {video_id}",
        f"**Generated on:** {date.today().isoformat()}",
        "",
        "## Transcript with timestamps",
        "",
    ]
    for seg, sec in zip(segments, secs):
        text = str(seg.get("text", "")).replace("\n", " ").strip()
        if text:
            lines.append(f"{fmt(sec, long_form)} {text}")
    return "\n".join(lines) + "\n", title


def main():
    ap = argparse.ArgumentParser(description="Build transcript Markdown from JSON segments.")
    ap.add_argument("--input", help="JSON file (default: stdin)")
    ap.add_argument("--output", default=".", help="Output directory")
    args = ap.parse_args()

    raw = Path(args.input).read_text(encoding="utf-8") if args.input else sys.stdin.read()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON: {exc}", file=sys.stderr)
        sys.exit(1)

    content, title = build(data)
    out_dir = Path(args.output).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = unique_path(out_dir, sanitise_filename(title))
    out_path.write_text(content, encoding="utf-8")
    print(str(out_path))


if __name__ == "__main__":
    main()

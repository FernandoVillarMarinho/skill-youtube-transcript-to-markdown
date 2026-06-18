#!/usr/bin/env python3
"""
fetch_transcript.py — YouTube Transcript to Markdown

Usage:
    python fetch_transcript.py <youtube_url> [--output <directory>]

Downloads the transcript of a YouTube video (with timestamps) and writes it
to a Markdown .md file named after the sanitized video title.
"""

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse


# ──────────────────────────────────────────────
# 1. URL parsing
# ──────────────────────────────────────────────

def extract_video_id(url: str) -> str:
    """
    Extract the YouTube video ID from various URL formats:
      - https://www.youtube.com/watch?v=VIDEO_ID
      - https://youtu.be/VIDEO_ID
      - https://www.youtube.com/embed/VIDEO_ID
      - https://youtube.com/shorts/VIDEO_ID
    Raises ValueError if the URL is not a recognised YouTube URL.
    """
    parsed = urlparse(url)
    host = parsed.netloc.lower().replace("www.", "")

    if host in ("youtube.com", "m.youtube.com"):
        if parsed.path == "/watch":
            params = parse_qs(parsed.query)
            if "v" in params and params["v"]:
                return params["v"][0]
        # /embed/ID, /shorts/ID, /live/ID
        match = re.match(r"^/(embed|shorts|live|v)/([A-Za-z0-9_-]{11})", parsed.path)
        if match:
            return match.group(2)
    elif host == "youtu.be":
        vid = parsed.path.lstrip("/").split("?")[0]
        if vid:
            return vid

    raise ValueError(
        f"'{url}' does not look like a valid YouTube video URL.\n"
        "Expected formats:\n"
        "  https://www.youtube.com/watch?v=VIDEO_ID\n"
        "  https://youtu.be/VIDEO_ID"
    )


# ──────────────────────────────────────────────
# 2. Video title fetching
# ──────────────────────────────────────────────

def fetch_title(video_id: str) -> str:
    """Fetch the video title using yt-dlp (no download, just metadata)."""
    try:
        import yt_dlp  # noqa: PLC0415

        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "nocheckcertificate": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(
                f"https://www.youtube.com/watch?v={video_id}", download=False
            )
            return info.get("title") or video_id
    except ImportError:
        # yt-dlp not available — fall back to the video ID as a title
        return video_id
    except Exception as exc:
        err_str = str(exc).lower()
        if any(k in err_str for k in ("private", "removed", "unavailable", "age")):
            raise RuntimeError(
                f"The video '{video_id}' is private, removed, or unavailable."
            ) from exc
        # Non-fatal: title not essential; fall back
        return video_id


# ──────────────────────────────────────────────
# 3. Transcript fetching
# ──────────────────────────────────────────────

LANGUAGE_PRIORITY = ["pt", "pt-BR", "pt-PT", "en", "en-US", "en-GB"]


def fetch_transcript(video_id: str):
    """
    Fetch the best available transcript for the video.
    Returns a list of dicts: [{"start": float, "text": str}, ...]

    Selection order:
      1. Manual transcript in the video's original language
      2. Manual transcript in Portuguese (any variant)
      3. Manual transcript in English (any variant)
      4. Auto-generated transcript in original language
      5. Auto-generated transcript in Portuguese
      6. Auto-generated transcript in English
      7. Any other transcript (first available)
    """
    try:
        from youtube_transcript_api import (  # noqa: PLC0415
            NoTranscriptFound,
            TranscriptsDisabled,
            YouTubeTranscriptApi,
        )
    except ImportError as exc:
        raise RuntimeError(
            "The 'youtube-transcript-api' package is not installed.\n"
            "Run: pip install youtube-transcript-api --break-system-packages"
        ) from exc

    api = YouTubeTranscriptApi()

    try:
        transcript_list = api.list(video_id)
    except TranscriptsDisabled:
        raise RuntimeError(
            f"Transcripts (captions) are disabled for video '{video_id}'."
        )
    except Exception as exc:
        err_str = str(exc).lower()
        if "403" in err_str or "forbidden" in err_str:
            raise RuntimeError(
                "YouTube blocked the transcript request (HTTP 403).\n"
                "This can happen due to IP restrictions in the current environment.\n"
                "Try running the script locally on your machine."
            ) from exc
        if "private" in err_str or "unavailable" in err_str:
            raise RuntimeError(
                f"The video '{video_id}' is private or unavailable."
            ) from exc
        raise RuntimeError(f"Failed to retrieve transcript list: {exc}") from exc

    # Collect all transcripts
    all_transcripts = list(transcript_list)
    if not all_transcripts:
        raise RuntimeError(f"No transcripts found for video '{video_id}'.")

    manual = [t for t in all_transcripts if not t.is_generated]
    auto = [t for t in all_transcripts if t.is_generated]

    def find_by_lang(pool, prefixes):
        for prefix in prefixes:
            for t in pool:
                if t.language_code == prefix or t.language_code.startswith(prefix + "-"):
                    return t
        return None

    # Try each priority tier
    chosen = None

    # Tier 1: manual, original language (first manual that isn't pt or en)
    non_en_pt_manual = [
        t for t in manual
        if not t.language_code.startswith("pt") and not t.language_code.startswith("en")
    ]
    if non_en_pt_manual:
        chosen = non_en_pt_manual[0]

    # Tier 2: manual Portuguese
    if chosen is None:
        chosen = find_by_lang(manual, ["pt", "pt-BR", "pt-PT"])

    # Tier 3: manual English
    if chosen is None:
        chosen = find_by_lang(manual, ["en", "en-US", "en-GB"])

    # Tier 4: manual any
    if chosen is None and manual:
        chosen = manual[0]

    # Tier 5: auto, original language
    if chosen is None:
        non_en_pt_auto = [
            t for t in auto
            if not t.language_code.startswith("pt") and not t.language_code.startswith("en")
        ]
        if non_en_pt_auto:
            chosen = non_en_pt_auto[0]

    # Tier 6: auto Portuguese
    if chosen is None:
        chosen = find_by_lang(auto, ["pt", "pt-BR", "pt-PT"])

    # Tier 7: auto English
    if chosen is None:
        chosen = find_by_lang(auto, ["en", "en-US", "en-GB"])

    # Tier 8: any
    if chosen is None and auto:
        chosen = auto[0]

    if chosen is None:
        raise RuntimeError(f"No usable transcript found for video '{video_id}'.")

    try:
        fetched = chosen.fetch()
        # New API returns FetchedTranscript object; convert to list of dicts
        segments = [{"start": s.start, "text": s.text} for s in fetched]
        return segments
    except Exception as exc:
        raise RuntimeError(f"Failed to download transcript: {exc}") from exc


# ──────────────────────────────────────────────
# 4. Timestamp formatting
# ──────────────────────────────────────────────

def format_timestamp(seconds: float, long_form: bool) -> str:
    """Format seconds as [MM:SS] or [HH:MM:SS]."""
    total = int(seconds)
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if long_form:
        return f"[{h:02d}:{m:02d}:{s:02d}]"
    return f"[{m:02d}:{s:02d}]"


# ──────────────────────────────────────────────
# 5. File name sanitisation
# ──────────────────────────────────────────────

INVALID_CHARS = re.compile(r'[/\\:*?"<>|]')


def sanitise_filename(title: str, max_len: int = 100) -> str:
    """Turn a video title into a safe file name (without extension)."""
    name = INVALID_CHARS.sub("", title)       # remove forbidden chars
    name = re.sub(r"\s+", "-", name.strip())  # spaces → hyphens
    name = re.sub(r"-{2,}", "-", name)        # collapse multiple hyphens
    name = name.strip("-")                     # trim leading/trailing hyphens
    name = name[:max_len].rstrip("-")
    return name or "video"


def unique_path(directory: Path, stem: str, suffix: str = ".md") -> Path:
    """Return a path that does not yet exist, adding -1, -2 … as needed."""
    candidate = directory / f"{stem}{suffix}"
    if not candidate.exists():
        return candidate
    n = 1
    while True:
        candidate = directory / f"{stem}-{n}{suffix}"
        if not candidate.exists():
            return candidate
        n += 1


# ──────────────────────────────────────────────
# 6. Markdown generation
# ──────────────────────────────────────────────

def build_markdown(title: str, video_id: str, segments: list) -> str:
    """Assemble the Markdown content."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    today = date.today().isoformat()

    # Determine timestamp format based on total duration
    max_start = max((s["start"] for s in segments), default=0)
    long_form = max_start >= 3600

    lines = [
        f"# {title}",
        "",
        f"**URL:** {url}",
        f"**Video ID:** {video_id}",
        f"**Generated on:** {today}",
        "",
        "## Transcript with timestamps",
        "",
    ]

    for seg in segments:
        ts = format_timestamp(seg["start"], long_form)
        text = seg["text"].replace("\n", " ").strip()
        if text:
            lines.append(f"{ts} {text}")

    return "\n".join(lines) + "\n"


# ──────────────────────────────────────────────
# 7. Main entry point
# ──────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Download a YouTube transcript and save it as a Markdown file."
    )
    parser.add_argument("url", help="YouTube video URL")
    parser.add_argument(
        "--output",
        default=".",
        help="Output directory (default: current directory)",
    )
    args = parser.parse_args()

    url = args.url.strip()
    output_dir = Path(args.output).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Step 1 — validate URL and extract ID
    try:
        video_id = extract_video_id(url)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Video ID: {video_id}", file=sys.stderr)

    # Step 2 — fetch title
    try:
        title = fetch_title(video_id)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Title: {title}", file=sys.stderr)

    # Step 3 — fetch transcript
    try:
        segments = fetch_transcript(video_id)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    print(f"Segments fetched: {len(segments)}", file=sys.stderr)

    # Step 4 — build Markdown
    content = build_markdown(title, video_id, segments)

    # Step 5 — write file
    stem = sanitise_filename(title)
    out_path = unique_path(output_dir, stem)

    try:
        out_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: Could not write file '{out_path}': {exc}", file=sys.stderr)
        sys.exit(1)

    # Success — print the path so callers can pick it up
    print(str(out_path))


if __name__ == "__main__":
    main()

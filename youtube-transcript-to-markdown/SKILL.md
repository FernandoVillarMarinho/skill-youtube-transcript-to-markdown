---
name: youtube-transcript-to-markdown
description: >-
  Use this skill whenever the user provides a YouTube URL and wants the
  transcript, captions, or subtitles extracted and saved to a file. Triggers on
  any mention of a YouTube link combined with words like transcript, transcricao,
  legenda, caption, subtitle, extract text from video, get the text, baixar
  transcricao, converter para markdown, or similar intent. Also trigger if the
  user pastes a youtube.com or youtu.be URL and asks to save, download, convert,
  or get the content of the video. This skill handles the full pipeline: URL
  validation, video ID extraction, title fetch, transcript fetch with language
  priority, and sanitized Markdown file output. It supports TWO extraction paths
  — a direct Python/API path and a browser-based fallback — so it works even in
  sandboxed environments where YouTube blocks the server IP.
---

# YouTube Transcript to Markdown

Extract a YouTube video's transcript (with timestamps) and save it as a clean
Markdown `.md` file named after the video title.

## What this skill produces

A `.md` file named after the sanitized video title, containing:

```markdown
# Video Title

**URL:** https://www.youtube.com/watch?v=VIDEO_ID
**Video ID:** VIDEO_ID
**Generated on:** YYYY-MM-DD

## Transcript with timestamps

[00:00] First line of transcript.
[00:07] Next segment.
[01:23] Later segment.
```

---

## IMPORTANT: pick the right extraction path

There are two ways to get the transcript. **Decide based on the environment you
are running in.**

| Path | When to use | Network used |
|------|-------------|--------------|
| **A — Python/API** | You have a shell with unrestricted outbound network (a normal local machine, a CI box, a dev container that can reach `youtube.com`). | The machine running the script |
| **B — Browser/DOM** | You are in a sandboxed assistant environment (e.g. **Claude Cowork**, agent VMs) where the shell's IP is **blocked by YouTube (HTTP 403)**, or where `pip install` of `yt-dlp`/`youtube-transcript-api` times out or is unavailable. Requires a connected browser (Claude in Chrome). | The **user's browser**, i.e. the user's own IP |

> **Why this matters (learned the hard way):** In the Cowork sandbox the
> Python path fails — `youtube-transcript-api` returns **HTTP 403** because
> YouTube blocks the datacenter IP, and even a direct fetch of the caption
> `baseUrl` (`fmt=json3` / XML) comes back **empty** because YouTube now
> requires a per-request "pot" token. `pip install yt-dlp` also tends to time
> out there. The reliable fallback is to drive the **user's browser**, which
> uses the user's residential IP and renders the transcript panel for you.

**Recommended default in Cowork / agent sandboxes: go straight to Path B.**
Try Path A first only if you know the shell can reach YouTube.

---

## Path A — Python / API (local or unrestricted network)

1. Install dependencies (once per environment):
   ```bash
   pip install youtube-transcript-api yt-dlp --break-system-packages
   ```

2. Run the bundled script:
   ```bash
   python scripts/fetch_transcript.py "https://www.youtube.com/watch?v=VIDEO_ID" --output /path/to/folder
   ```

The script validates the URL, fetches the title, selects the best transcript by
language priority, formats timestamps, and writes the `.md` file. It prints the
output path on success.

**If the script prints an HTTP 403 / "blocked" / "IP restriction" error, or
hangs on install → STOP and switch to Path B.** Do not retry the script; the IP
is blocked and retrying will not help.

---

## Path B — Browser / DOM extraction (sandbox-safe)

This path uses the **Claude in Chrome** tools (`mcp__Claude_in_Chrome__*`). It
scrapes YouTube's own transcript panel from the rendered page, so it works
wherever the user's browser works.

### Step-by-step

1. **Connect to the browser.** `list_connected_browsers` → `select_browser`
   with the returned `deviceId`.

2. **Open the video.** `navigate` to `https://www.youtube.com/watch?v=VIDEO_ID`.
   Note the `tabId` from the result.

3. **Open the transcript panel and extract segments.** Run the script in
   `scripts/extract_in_page.js` with the `javascript_tool` (paste its contents
   as `text`). It:
   - reads the title from `ytInitialPlayerResponse.videoDetails.title`
     (fallback: `document.title` minus the trailing `" - YouTube"`);
   - finds and clicks the visible **"Show transcript" / "Mostrar transcrição"**
     button (matches `aria-label` / text `/transcript|transcri[cç][aã]o/i`);
   - waits for the modern transcript panel
     (`ytd-engagement-panel-section-list-renderer[target-id="PAmodern_transcript_view"]`)
     to reach `visibility = ...EXPANDED`;
   - reads every `transcript-segment-view-model` element — timestamp from
     `.ytwTranscriptSegmentViewModelTimestamp`, text from
     `span.ytAttributedStringHost`;
   - builds the full Markdown string and stashes it on `window.__YT_MD` and
     `window.__YT_META` (`{title, videoId, count}`).

4. **Read just the metadata** (small, safe to return):
   ```js
   JSON.stringify(window.__YT_META)
   ```

5. **Deliver the file. Pick ONE:**

   - **B1 — Browser download (simplest, no extra permissions).** Have the page
     trigger a Blob download (see the `downloadMarkdown()` helper at the bottom
     of `extract_in_page.js`, or call it directly). The file lands in the user's
     **Downloads** folder named `<sanitized-title>.md`. Tell the user where it
     is. Use this when you only need to hand the file to the user.

   - **B2 — Clipboard → workspace (when you must save into a mounted folder).**
     1. In the page: `await navigator.clipboard.writeText(window.__YT_MD)`
        (bring the browser to front first so the document is focused).
     2. Request clipboard access (`request_access` with `clipboardRead: true`)
        and read it with `read_clipboard`.
     3. Write the text to a `.md` file in the workspace and present it.

> **Critical gotcha — output truncation.** The `javascript_tool` result is
> **truncated at ~1000 characters**. A real transcript is tens of thousands of
> characters, so **never try to return `window.__YT_MD` through the tool result
> and reassemble it** — it will be cut off. Always move the full text via a
> Blob download (B1) or the clipboard (B2). Only return small things (metadata,
> counts, the first/last segment) through `javascript_tool`.

### If the transcript button isn't there
- The video may have captions disabled → no transcript available; tell the user.
- The panel may use the older `ytd-transcript-segment-renderer` elements on some
  clients — `extract_in_page.js` checks both selector families.
- Make sure the description area is loaded; scrolling the page once can help the
  "Show transcript" button render.

---

## Transcript language priority (both paths)

1. Manual transcript in the video's original language
2. Manual transcript in Portuguese (pt, pt-BR, pt-PT)
3. Manual transcript in English (en, en-US, en-GB)
4. Auto-generated transcript in the original language
5. Auto-generated transcript in Portuguese
6. Auto-generated transcript in English
7. Any other available transcript (first found)

Manual transcripts are preferred over auto-generated ones (more accurate,
punctuated, often with speaker labels). In Path B, YouTube shows whichever
transcript track is active in the panel; if a language picker is present, pick
the manual/original track when possible.

## File naming rules

- File name = video title, with spaces → `-` and forbidden chars removed
  (`/ \ : * ? " < > |`).
- Multiple hyphens collapsed; leading/trailing hyphens trimmed.
- Truncated to 100 characters.
- If a file with the same name exists, add a numeric suffix: `title-1.md`, etc.

## Timestamp format

- Videos under 1 hour → `[MM:SS]`
- Videos 1 hour or longer → `[HH:MM:SS]`

## Files in this skill

- `SKILL.md` — this file.
- `scripts/fetch_transcript.py` — Path A: API-based extractor (local/unrestricted).
- `scripts/extract_in_page.js` — Path B: in-page extractor for Claude in Chrome.
- `scripts/build_markdown.py` — helper that turns a JSON of segments into the
  final `.md` (useful when you capture segments via clipboard and assemble in a
  shell).
- `reference/browser_method.md` — detailed Path B walkthrough, exact selectors,
  and troubleshooting.

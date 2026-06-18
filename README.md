# skill-youtube-transcript-to-markdown

A portable **Claude skill** that extracts a YouTube video's transcript (with
timestamps) and saves it as a clean Markdown `.md` file named after the video
title.

It ships with **two extraction paths** so it works both on a normal machine and
inside sandboxed agent environments (like **Claude Cowork**) where YouTube
blocks the server IP:

- **Path A — Python/API:** uses `youtube-transcript-api` + `yt-dlp`. Best on a
  local machine or any host with unrestricted access to `youtube.com`.
- **Path B — Browser/DOM:** drives the user's own browser (via the *Claude in
  Chrome* tools) and scrapes YouTube's transcript panel. Works where the server
  IP is blocked, because requests come from the user's IP.

> Built and refined inside Claude Cowork after discovering that the API path
> alone fails in the sandbox (HTTP 403 + empty caption responses). See
> [`youtube-transcript-to-markdown/reference/browser_method.md`](youtube-transcript-to-markdown/reference/browser_method.md)
> for the full story and exact DOM selectors.

---

## What you get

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

Timestamps are `[MM:SS]` for videos under an hour and `[HH:MM:SS]` for longer
videos. Filenames are sanitized from the video title.

---

## Repository layout

```
skill-youtube-transcript-to-markdown/        <- this repo
├── README.md
├── LICENSE
├── .gitignore
└── youtube-transcript-to-markdown/          <- the skill (folder name matches the skill `name`)
    ├── SKILL.md                             <- instructions Claude reads
    ├── scripts/
    │   ├── fetch_transcript.py              <- Path A: API extractor
    │   ├── extract_in_page.js               <- Path B: in-page browser extractor
    │   └── build_markdown.py                <- helper: JSON segments -> .md
    └── reference/
        └── browser_method.md                <- detailed Path B walkthrough
```

The actual skill lives in the `youtube-transcript-to-markdown/` subfolder. Keep
that folder name unchanged — it must match the `name:` field in `SKILL.md`.

---

## Installation

### Option 1 — One-click `.skill` file (Claude Cowork / desktop) — recommended

Download the packaged skill and open it — the Claude desktop app shows a
**Save skill** button:

- **Latest:** [`youtube-transcript-to-markdown.skill`](https://github.com/FernandoVillarMarinho/skill-youtube-transcript-to-markdown/releases/latest/download/youtube-transcript-to-markdown.skill)
- **All releases:** [Releases page](https://github.com/FernandoVillarMarinho/skill-youtube-transcript-to-markdown/releases)
  ([`v1.0.0`](https://github.com/FernandoVillarMarinho/skill-youtube-transcript-to-markdown/releases/tag/v1.0.0))

(A `.skill` file is just a zip of the skill folder with a `.skill` extension.)

### Option 2 — Clone from GitHub (Claude Code / any agent)

```bash
git clone https://github.com/FernandoVillarMarinho/skill-youtube-transcript-to-markdown.git
```

Then copy the inner skill folder into your skills directory:

```bash
# Claude Code (user-level skills)
mkdir -p ~/.claude/skills
cp -r skill-youtube-transcript-to-markdown/youtube-transcript-to-markdown ~/.claude/skills/
```

Or, for a project-scoped skill, copy it into your project's `.claude/skills/`.

### Option 3 — Build the `.skill` yourself

```bash
cd skill-youtube-transcript-to-markdown
zip -r youtube-transcript-to-markdown.skill youtube-transcript-to-markdown \
    -x '*/__pycache__/*'
```

Open the resulting file with the Claude desktop app.

---

## Usage

Once installed, just give Claude a YouTube link and ask for the transcript, e.g.:

> Baixe a transcrição deste vídeo em markdown: https://www.youtube.com/watch?v=VIDEO_ID

Claude reads `SKILL.md` and picks the right path automatically.

### Running Path A manually

```bash
pip install youtube-transcript-api yt-dlp --break-system-packages
python youtube-transcript-to-markdown/scripts/fetch_transcript.py \
    "https://www.youtube.com/watch?v=VIDEO_ID" --output .
```

If it prints an **HTTP 403 / IP restriction** error, the environment is blocked —
use Path B (browser) instead. Don't retry; the IP block won't clear on retry.

### Path B (browser) in short

1. Connect a browser with the *Claude in Chrome* tools.
2. Navigate to the watch URL.
3. Run `youtube-transcript-to-markdown/scripts/extract_in_page.js` in the page.
4. Deliver the file via a Blob download (to *Downloads*) or via the clipboard.

Full details and current YouTube selectors are in
[`youtube-transcript-to-markdown/reference/browser_method.md`](youtube-transcript-to-markdown/reference/browser_method.md).

---

## Requirements

- **Path A:** Python 3.9+, `youtube-transcript-api`, `yt-dlp` (optional, for
  better titles).
- **Path B:** an agent with browser-automation tools (e.g. Claude in Chrome) and
  a logged-in/normal browser session.

No API keys, accounts, or credentials are required for either path.

---

## Language priority

1. Manual transcript in the original language
2. Manual transcript in Portuguese (pt, pt-BR, pt-PT)
3. Manual transcript in English (en, en-US, en-GB)
4. Auto-generated, original language → 5. auto pt → 6. auto en → 7. any other

---

## Notes & limitations

- Works only with videos that have captions/transcripts available.
- Auto-generated transcripts have no punctuation/speaker labels and may contain
  recognition errors.
- This project is not affiliated with YouTube or Google. Respect YouTube's Terms
  of Service and the content owners' rights when using transcripts.

## License

[MIT](LICENSE) © 2026 FernandoVillarMarinho

# Path B — Browser/DOM extraction (detailed walkthrough)

This is the reliable method inside sandboxed agent environments (Claude Cowork,
agent VMs) where YouTube blocks the server IP. It drives the **user's browser**
through the Claude in Chrome tools (`mcp__Claude_in_Chrome__*`), so requests come
from the user's own IP and the transcript panel renders normally.

## Why the Python path fails in the sandbox

Observed in Claude Cowork on a real video (`mm2gxlCo5TU`, ~2h49m, 1268 segments):

- `youtube-transcript-api` → **HTTP 403** ("YouTube blocked the transcript
  request"). The datacenter IP is blocked.
- Direct fetch of the caption `baseUrl` with `&fmt=json3` → **HTTP 200 but empty
  body**. Default XML and `srv3`/`vtt` formats also came back empty. YouTube now
  requires a per-request **"pot" (proof-of-origin) token** that a plain `fetch`
  doesn't have.
- `pip install yt-dlp` → repeatedly **timed out** (the command exceeds the
  shell's per-call timeout, and background installs don't persist between calls).

Conclusion: don't fight the IP block. Use the browser.

## Procedure

1. `list_connected_browsers` → pick the local one → `select_browser(deviceId)`.
2. `navigate("https://www.youtube.com/watch?v=VIDEO_ID")`. Keep the `tabId`.
3. Run `scripts/extract_in_page.js` via `javascript_tool(text=<file contents>, tabId=...)`.
   It returns a small JSON like
   `{"ok":true,"title":"...","videoId":"...","count":1268,"chars":150497,...}`.
4. Deliver the file:
   - **B1 (Downloads):** `javascript_tool(text="window.downloadMarkdown()")`.
     Saves `<sanitized-title>.md` to the user's Downloads. Confirmed working.
   - **B2 (workspace):** bring Chrome to front, run
     `javascript_tool(text="window.copyMarkdown()")`, then `request_access`
     with `clipboardRead:true`, `read_clipboard`, and write the text into the
     mounted folder with the file tools. Present it.

## Exact selectors (current YouTube, mid-2026)

Modern transcript UI (what live YouTube uses now):

- Engagement panel: `ytd-engagement-panel-section-list-renderer[target-id="PAmodern_transcript_view"]`.
  Watch its `visibility` attribute flip to `ENGAGEMENT_PANEL_VISIBILITY_EXPANDED`.
- Each line: `transcript-segment-view-model` (there were 1268 of these).
  - Timestamp (visible): `div.ytwTranscriptSegmentViewModelTimestamp` → e.g. `2:49:24`.
  - Timestamp a11y label (AVOID — it's the spoken form like
    "2 horas, 49 minutos e 24 segundos"): `div.ytwTranscriptSegmentViewModelTimestampA11yLabel`.
  - Text: `span.ytAttributedStringHost`. **Read the text from this span, not from
    the element's `textContent`** — otherwise the a11y timestamp label leaks into
    the last segments.

Legacy UI (older clients / some embeds), still handled as a fallback:

- Each line: `ytd-transcript-segment-renderer`.
  - Timestamp: `.segment-timestamp`. Text: `.segment-text`.

The "Show transcript" button label is locale-dependent: English
"Show transcript", Portuguese "Mostrar transcrição". Match on
`/transcript|transcri[cç][aã]o/i` over `aria-label` + `textContent`, click only
visible elements (`offsetParent !== null`), and exclude close/hide variants.

## The truncation gotcha (important)

The Claude in Chrome `javascript_tool` **truncates its returned string at about
1000 characters**. A full transcript is far larger (this one was ~150 KB), so:

- **Do** stash the Markdown on `window.__YT_MD` and return only small metadata.
- **Do** move the full text out via a Blob download or the clipboard.
- **Don't** try to slice `window.__YT_MD` into chunks and read them back through
  `javascript_tool` — at ~950 usable chars/chunk a long transcript needs
  hundreds of round trips. It's not viable. (Tested: even base64 chunking hits
  the same wall.)

## Troubleshooting

- **No segments found:** captions may be disabled (no transcript exists); or the
  page hadn't finished loading — scroll once and re-click "Show transcript".
- **Clipboard copy fails ("document not focused"):** bring the browser tab to
  the foreground before calling `window.copyMarkdown()`.
- **`request_access` times out:** the user didn't approve the OS dialog. Fall
  back to B1 (Blob download to Downloads), which needs no extra permission.

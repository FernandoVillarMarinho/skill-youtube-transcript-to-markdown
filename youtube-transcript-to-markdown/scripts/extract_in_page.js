/*
 * extract_in_page.js — Path B (browser/DOM) extractor for YouTube transcripts.
 *
 * Run this in the YouTube watch page via the Claude in Chrome `javascript_tool`
 * (paste the whole file as the `text` argument). It opens the transcript panel,
 * scrapes every segment, builds the Markdown, and stashes it on the window.
 *
 * After running, read ONLY small values back through javascript_tool, e.g.:
 *     JSON.stringify(window.__YT_META)
 * NEVER return window.__YT_MD directly — the tool result truncates at ~1000
 * chars. Deliver the full text via downloadMarkdown() (Blob download) or the
 * clipboard. See SKILL.md and reference/browser_method.md.
 *
 * Returns (last expression): a JSON string with {ok, title, videoId, count}.
 */

(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---- 1. Title + video id -------------------------------------------------
  const pr = window.ytInitialPlayerResponse;
  const videoId =
    (pr && pr.videoDetails && pr.videoDetails.videoId) ||
    new URLSearchParams(location.search).get("v") ||
    "";
  const title =
    (pr && pr.videoDetails && pr.videoDetails.title) ||
    document.title.replace(/\s*-\s*YouTube\s*$/, "").trim() ||
    videoId;

  // ---- 2. Open the transcript panel ---------------------------------------
  const TRANSCRIPT_RE = /transcript|transcri[cç][aã]o/i;
  const clickShowTranscript = () => {
    const els = [
      ...document.querySelectorAll(
        "button, tp-yt-paper-button, yt-button-shape, ytd-button-renderer, a"
      ),
    ];
    // Prefer a visible "Show transcript / Mostrar transcrição" control.
    const candidates = els.filter((b) => {
      const label = ((b.getAttribute("aria-label") || "") + " " + b.textContent).trim();
      return TRANSCRIPT_RE.test(label) && !/fechar|close|hide|ocultar/i.test(label);
    });
    let clicked = 0;
    for (const b of candidates) {
      if (b.offsetParent !== null) {
        b.click();
        clicked++;
      }
    }
    return clicked;
  };

  clickShowTranscript();

  // ---- 3. Wait for segments to render -------------------------------------
  // Modern YouTube: transcript-segment-view-model. Legacy: ytd-transcript-segment-renderer.
  const SEL_MODERN = "transcript-segment-view-model";
  const SEL_LEGACY = "ytd-transcript-segment-renderer";
  let segEls = [];
  for (let i = 0; i < 40; i++) {
    segEls = [...document.querySelectorAll(SEL_MODERN)];
    if (!segEls.length) segEls = [...document.querySelectorAll(SEL_LEGACY)];
    if (segEls.length) break;
    if (i === 6) clickShowTranscript(); // retry the click in case the panel wasn't ready
    await sleep(350);
  }

  if (!segEls.length) {
    window.__YT_META = { ok: false, error: "no-transcript", title, videoId };
    return JSON.stringify(window.__YT_META);
  }

  // ---- 4. Extract {time, text} for every segment --------------------------
  const isLegacy = segEls[0].matches(SEL_LEGACY);
  const segs = segEls
    .map((el) => {
      let time = "";
      let text = "";
      if (isLegacy) {
        const ts = el.querySelector(".segment-timestamp");
        const tx = el.querySelector(".segment-text, yt-formatted-string.segment-text");
        time = ts ? ts.textContent.trim() : "";
        text = tx ? tx.textContent.trim() : "";
      } else {
        const ts = el.querySelector(".ytwTranscriptSegmentViewModelTimestamp");
        const tx = el.querySelector("span.ytAttributedStringHost");
        time = ts ? ts.textContent.trim() : "";
        text = tx ? tx.textContent.trim() : "";
      }
      return { time, text: (text || "").replace(/\s+/g, " ").trim() };
    })
    .filter((s) => s.text);

  // ---- 5. Normalise timestamps + build Markdown ----------------------------
  const toSeconds = (t) => {
    const p = t.split(":").map(Number);
    if (p.length === 3) return p[0] * 3600 + p[1] * 60 + p[2];
    if (p.length === 2) return p[0] * 60 + p[1];
    return p[0] || 0;
  };
  const maxSec = segs.reduce((m, s) => Math.max(m, toSeconds(s.time)), 0);
  const longForm = maxSec >= 3600;
  const pad = (n) => String(n).padStart(2, "0");
  const fmt = (t) => {
    const total = toSeconds(t);
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    return longForm ? `[${pad(h)}:${pad(m)}:${pad(s)}]` : `[${pad(m)}:${pad(s)}]`;
  };

  const today = new Date().toISOString().slice(0, 10);
  const header =
    `# ${title}\n\n` +
    `**URL:** https://www.youtube.com/watch?v=${videoId}\n` +
    `**Video ID:** ${videoId}\n` +
    `**Generated on:** ${today}\n\n` +
    `## Transcript with timestamps\n\n`;
  const body = segs.map((s) => `${fmt(s.time)} ${s.text}`).join("\n");
  const md = header + body + "\n";

  // ---- 6. Stash on window (do NOT return md through javascript_tool) -------
  window.__YT_MD = md;
  window.__YT_META = {
    ok: true,
    title,
    videoId,
    count: segs.length,
    chars: md.length,
    first: segs[0],
    last: segs[segs.length - 1],
  };

  // Sanitised filename, mirrors the Python rules.
  const sanitize = (t) =>
    (t.replace(/[/\\:*?"<>|]/g, "").replace(/\s+/g, "-").replace(/-{2,}/g, "-").replace(/^-+|-+$/g, "").slice(0, 100) || "video");

  // Helper the caller can invoke later to download the file to the user's
  // Downloads folder (Path B1). Safe because it never routes text through a
  // tool result.
  window.downloadMarkdown = () => {
    const blob = new Blob([window.__YT_MD], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = sanitize(title) + ".md";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(url);
      a.remove();
    }, 4000);
    return "download-triggered: " + a.download;
  };

  // Helper for Path B2: copy the full Markdown to the OS clipboard. The browser
  // tab must be focused for navigator.clipboard to succeed.
  window.copyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(window.__YT_MD);
      return "copied:" + window.__YT_MD.length;
    } catch (e) {
      return "copy-failed:" + e;
    }
  };

  return JSON.stringify(window.__YT_META);
})();

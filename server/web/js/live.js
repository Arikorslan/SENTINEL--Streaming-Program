// Live video: MJPEG stream client with snapshot-polling fallback.
//
// Each visible camera holds one long-lived `fetch` to /api/cameras/{id}/stream (so the bearer
// token still applies) and shows each JPEG part as it arrives. Plain HTTP/1.1 allows about six
// connections per origin, so at most MAX_BROWSER_STREAMS feeds stream at once; the rest, and
// older backends without the stream endpoint, fall back to polling snapshots.
/* global authenticatedFetch, showLogin, currentUser, activeTab, sessionGeneration */
"use strict";

const SNAPSHOT_INTERVAL_MS = 400;
const MAX_BROWSER_STREAMS = 4;
const STALE_FRAME_MS = 5000; // hide the image when no frame arrives for this long
const STREAM_RETRY_MS = 30000; // after 404/429, poll for this long before trying to stream again
const RETRY_DELAYS_MS = [1000, 2000, 5000, 10000];
let activeStreams = 0;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// ---- multipart/x-mixed-replace parser ----------------------------------------------------------

const HEADER_END = [13, 10, 13, 10]; // \r\n\r\n

function indexOfSequence(buffer, sequence, from) {
  outer: for (let i = from; i <= buffer.length - sequence.length; i++) {
    for (let j = 0; j < sequence.length; j++) {
      if (buffer[i + j] !== sequence[j]) continue outer;
    }
    return i;
  }
  return -1;
}

// Incremental parser: push() network chunks, get back complete JPEG parts (as Uint8Array).
// Every part must carry Content-Length, which the Sentinel backend always sends.
class MjpegParser {
  constructor(maxPartBytes = 8 * 1024 * 1024) {
    this.buffer = new Uint8Array(0);
    this.maxPartBytes = maxPartBytes;
  }

  push(chunk) {
    const joined = new Uint8Array(this.buffer.length + chunk.length);
    joined.set(this.buffer);
    joined.set(chunk, this.buffer.length);
    this.buffer = joined;
    const frames = [];
    for (;;) {
      const headerEnd = indexOfSequence(this.buffer, HEADER_END, 0);
      if (headerEnd < 0) {
        if (this.buffer.length > 4096) throw new Error("Invalid stream header");
        break;
      }
      const header = new TextDecoder("ascii").decode(this.buffer.subarray(0, headerEnd));
      const match = /content-length:\s*(\d+)/i.exec(header);
      if (!match) throw new Error("Stream part without Content-Length");
      const length = Number(match[1]);
      if (length > this.maxPartBytes) throw new Error("Stream part too large");
      const start = headerEnd + HEADER_END.length;
      if (this.buffer.length < start + length) break;
      frames.push(this.buffer.slice(start, start + length));
      // Skip the CRLF after the body; the next header search starts at the boundary line.
      this.buffer = this.buffer.slice(start + length);
    }
    return frames;
  }
}

// ---- Feed lifecycle ----------------------------------------------------------------------------

const feedsByElement = new Map();
const viewport =
  typeof IntersectionObserver === "function"
    ? new IntersectionObserver((entries) => {
        for (const entry of entries) {
          const feed = feedsByElement.get(entry.target);
          if (feed) feed.onScreen = entry.isIntersecting;
        }
      })
    : null;

// Lifetime: false ends the feed loop for good (signed out, stopped or a newer session).
function feedActive(feed) {
  return Boolean(currentUser && !feed.stopped && feed.session === sessionGeneration);
}

// Display: false only pauses the loop. Cards are built before they are attached to the grid,
// so a not-yet-connected image must wait here rather than end the feed.
function feedVisible(feed) {
  return activeTab === "live" && !document.hidden && feed.onScreen && feed.img.isConnected;
}

function showFrame(img, bytes) {
  const url = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
  const previous = img.dataset.url;
  img.src = url;
  img.dataset.url = url;
  img.hidden = false;
  if (previous) URL.revokeObjectURL(previous);
}

// One snapshot request: "ok", "auth" (signed out) or "error".
async function pollOnce(feed) {
  try {
    const response = await authenticatedFetch("/api/cameras/" + feed.id + "/snapshot");
    if (response.status === 401) return "auth";
    if (!response.ok) {
      feed.img.hidden = true;
      return "error";
    }
    const bytes = new Uint8Array(await response.arrayBuffer());
    if (feedActive(feed)) showFrame(feed.img, bytes);
    return "ok";
  } catch {
    feed.img.hidden = true;
    return "error";
  }
}

// Stream until the connection ends or the feed is hidden/stopped. Returns "ended", "auth",
// "unsupported" (use snapshots for a while) or "error".
async function streamFeed(feed) {
  const controller = new AbortController();
  let response;
  try {
    response = await authenticatedFetch("/api/cameras/" + feed.id + "/stream", {
      signal: controller.signal,
    });
  } catch {
    return "error";
  }
  if (response.status === 401) return "auth";
  if (response.status === 404 || response.status === 429 || !response.body) {
    controller.abort();
    return "unsupported";
  }
  if (!response.ok) return "error";
  const reader = response.body.getReader();
  const parser = new MjpegParser();
  let lastFrame = Date.now();
  const watchdog = setInterval(() => {
    if (!feedActive(feed) || !feedVisible(feed)) controller.abort();
    else if (Date.now() - lastFrame > STALE_FRAME_MS) feed.img.hidden = true;
  }, 500);
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return "ended";
      const frames = parser.push(value);
      // Only the newest complete frame is worth decoding.
      if (frames.length && feedActive(feed)) {
        showFrame(feed.img, frames[frames.length - 1]);
        lastFrame = Date.now();
      }
    }
  } catch {
    return feedActive(feed) && feedVisible(feed) ? "error" : "ended";
  } finally {
    clearInterval(watchdog);
    controller.abort();
  }
}

async function runFeed(feed) {
  let failures = 0;
  while (feedActive(feed)) {
    if (!feedVisible(feed)) {
      await sleep(300);
      continue;
    }
    if (Date.now() >= feed.streamRetryAt && activeStreams < MAX_BROWSER_STREAMS) {
      activeStreams++;
      let result;
      try {
        result = await streamFeed(feed);
      } finally {
        activeStreams--;
      }
      if (result === "auth") {
        if (feedActive(feed)) showLogin();
        break;
      }
      if (result === "unsupported") feed.streamRetryAt = Date.now() + STREAM_RETRY_MS;
      failures = result === "error" ? failures + 1 : 0;
      await sleep(result === "error" ? RETRY_DELAYS_MS[Math.min(failures, 4) - 1] : 250);
      continue;
    }
    if ((await pollOnce(feed)) === "auth") {
      if (feedActive(feed)) showLogin();
      break;
    }
    await sleep(SNAPSHOT_INTERVAL_MS);
  }
  if (feed.img.dataset.url) {
    URL.revokeObjectURL(feed.img.dataset.url);
    delete feed.img.dataset.url;
  }
}

// Start showing live video for `cameraId` in `img`; `container` is observed for visibility.
function startFeed(cameraId, img, container) {
  const feed = {
    id: cameraId,
    img,
    container,
    session: sessionGeneration,
    onScreen: !viewport,
    stopped: false,
    streamRetryAt: 0,
  };
  if (viewport) {
    feedsByElement.set(container, feed);
    viewport.observe(container);
  }
  runFeed(feed);
  return feed;
}

function stopFeed(feed) {
  if (!feed) return;
  feed.stopped = true;
  if (viewport) {
    viewport.unobserve(feed.container);
    feedsByElement.delete(feed.container);
  }
}

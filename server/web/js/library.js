// Recording library, playback, activity/audit lists and recording diagnostics.
/* global $, api, postJson, authenticatedFetch, element, action, notice, renderList, row, formatTime,
   cameraName, showLogin, refresh, releaseVideoBlob, currentUser, sessionToken, generation,
   videoBlobUrl:writable */
"use strict";

function recordingRow(recording) {
  const info = element("div");
  const size = (recording.size / 1e6).toFixed(1) + " MB";
  info.append(
    element("strong", cameraName(recording.camera_id)),
    element("p", formatTime(recording.created) + " · " + size, "muted"),
  );
  return row(
    info,
    action("▶ Play segment", () => playRecording(recording.id)),
  );
}

async function loadRecordings() {
  const recordings = await api("/recordings");
  if (!currentUser) return;
  renderList($("#recordingList"), recordings, recordingRow);
}

// Cookie sessions stream directly; bearer-only sessions download to a private blob URL first.
async function playRecording(id) {
  const player = $("#player");
  player.pause();
  player.removeAttribute("src");
  releaseVideoBlob();
  const url = "/api/recordings/" + id + "/video";
  if (sessionToken) {
    const usedToken = sessionToken;
    const response = await authenticatedFetch(url);
    if (response.status === 401) {
      showLogin();
      throw new Error("Session expired. Please sign in again.");
    }
    if (!response.ok) throw new Error("Recording unavailable");
    const blob = await response.blob();
    if (!currentUser || sessionToken !== usedToken) return;
    videoBlobUrl = URL.createObjectURL(blob);
    player.src = videoBlobUrl;
  } else {
    player.src = url;
  }
  player.hidden = false;
  await player.play();
}

// "events" rows describe camera activity; "audit" rows describe who did what.
function activityRow(entry) {
  const title = entry.kind
    ? cameraName(entry.camera_id) + " · " + entry.kind
    : entry.actor + " · " + entry.action;
  return row(
    element("strong", title),
    element("span", entry.details || entry.target || ""),
    element("small", formatTime(entry.created)),
  );
}

async function loadActivity(kind) {
  const entries = await api("/" + kind);
  if (!currentUser) return;
  renderList($(kind === "events" ? "#eventList" : "#auditList"), entries, activityRow);
}

function diagnosticsSummary(report) {
  const storage =
    "Storage writable: " +
    report.storage_writable +
    " · Free: " +
    report.free_mb +
    " MiB" +
    " · Required reserve: " +
    report.minimum_free_mb +
    " MiB" +
    " · Segment: " +
    report.segment_seconds +
    " s";
  const tools =
    "FFmpeg: " + (report.ffmpeg_path || "not found") + " · Media: " + report.media_directory;
  const encoder = report.recording_encoder
    ? element("p", "Recording encoder: " + report.recording_encoder)
    : null;
  return [
    element("p", report.encoder_message),
    ...(encoder ? [encoder] : []),
    element("p", storage),
    element("p", tools, "muted"),
    element("p", report.note, "muted"),
  ];
}

function diagnosticsCameraRow(camera) {
  const line = row(
    element("strong", camera.name + " · " + camera.stream_status + " · " + camera.recording_status),
    element("span", camera.hint),
  );
  if (!camera.enabled) return line;
  line.append(
    action("Finish segment now", async () => {
      if (!confirm("Close this camera's current segment now and encode it in the background?")) {
        return;
      }
      const result = await postJson("/cameras/" + camera.id + "/finalize", {});
      notice(result.message);
      await loadRecordingDiagnostics();
      await refresh(true);
    }),
  );
  return line;
}

async function loadRecordingDiagnostics() {
  const version = generation;
  const report = await api("/recording-diagnostics");
  if (!currentUser || generation !== version) return;
  const list = $("#recordingDiagnostics");
  list.replaceChildren(...diagnosticsSummary(report));
  for (const camera of report.cameras) list.append(diagnosticsCameraRow(camera));
}

$("#diagnoseRecording").onclick = async () => {
  try {
    await loadRecordingDiagnostics();
  } catch (error) {
    notice(error.message);
  }
};

$("#testRecording").onclick = async () => {
  const output = $("#recordingTestResult");
  $("#testRecording").disabled = true;
  output.textContent = "Testing temporary synthetic frames → H.264 encoding → decoding…";
  try {
    const result = await api("/recording-self-test", { method: "POST" });
    if (currentUser) output.textContent = result.message;
  } catch (error) {
    output.textContent = error.message;
  } finally {
    $("#testRecording").disabled = false;
  }
};

// Live camera grid (cards keyed by camera id) and the add-camera form.
/* global $, api, postJson, element, action, notice, refresh, startFeed, stopFeed,
   currentUser, cameras, sessionGeneration */
"use strict";

const NUMERIC_CAMERA_FIELDS = ["port", "onvif_port", "usb_index", "fps", "motion_threshold"];
const CAMERA_FEATURES = [
  ["recording", "Record"],
  ["motion", "Motion"],
  ["ai", "AI"],
];
const PTZ_COMMANDS = [
  ["←", { x: -0.4 }],
  ["↑", { y: 0.4 }],
  ["↓", { y: -0.4 }],
  ["→", { x: 0.4 }],
  ["＋", { zoom: 0.3 }],
  ["−", { zoom: -0.3 }],
  ["Stop", { x: 0, y: 0, zoom: 0 }],
];
const APPROVAL_WARNING =
  "Only approve cameras/providers you trust and are authorized to access. This exact host/IP and " +
  "port will be saved across restarts. Passwords and URL tokens are not included in the approval " +
  "list. Approval does not bypass provider authentication.";

// ---- Add-camera dialog -------------------------------------------------------------------------

async function openCamera() {
  try {
    const defaults = await api("/camera-defaults");
    if (!currentUser) return;
    const form = $("#cameraForm");
    for (const [key, value] of Object.entries(defaults)) {
      const field = form.elements[key];
      if (!field) continue;
      if (field.type === "checkbox") field.checked = value;
      else field.value = value;
    }
    $("#cameraError").textContent = "";
    $("#showRtspUrl").checked = false;
    $("#rtspUrl").type = "password";
    $("#cameraDialog").showModal();
  } catch (error) {
    notice(error.message);
  }
}

function cameraFormData(form) {
  const fields = new FormData(form);
  const data = Object.fromEntries(fields);
  for (const name of NUMERIC_CAMERA_FIELDS) data[name] = Number(data[name]);
  for (const [name] of CAMERA_FEATURES) data[name] = fields.has(name);
  return data;
}

// Ask the owner to approve a new network destination. Returns false if they decline.
// The prompt shows only host and port, never credentials or URL tokens.
async function approveDestinationIfNeeded(data) {
  const check = await postJson("/camera-targets/check", data);
  if (!check.approval_required) return true;
  const question =
    "Approve camera destination " + check.target + " on RTSP port " + check.port + "?\n\n";
  if (!confirm(question + APPROVAL_WARNING)) return false;
  await postJson("/camera-targets/approve", {
    target: check.target,
    port: check.port,
    confirmed: true,
  });
  return true;
}

async function submitCameraForm(event) {
  event.preventDefault();
  const data = cameraFormData(event.target);
  $("#saveCamera").disabled = true;
  $("#cameraError").textContent = "";
  try {
    if (!(await approveDestinationIfNeeded(data))) {
      $("#cameraError").textContent =
        "Cancelled. No new destination was approved and no camera was added.";
      return;
    }
    await postJson("/cameras", data);
    $("#cameraDialog").close();
    event.target.reset();
    await refresh(true);
  } catch (error) {
    $("#cameraError").textContent = error.message;
  } finally {
    $("#saveCamera").disabled = false;
  }
}

$("#showRtspUrl").onchange = () => {
  $("#rtspUrl").type = $("#showRtspUrl").checked ? "text" : "password";
};
$("#add").onclick = openCamera;
$("#firstCamera").onclick = openCamera;
$("#closeDialog").onclick = () => $("#cameraDialog").close();
$("#cameraForm").onsubmit = submitCameraForm;

// ---- Live grid ---------------------------------------------------------------------------------

function buildFeed(camera) {
  const feed = element("div", undefined, "feed");
  feed.append(element("p", "Waiting for camera · " + camera.name));
  const img = element("img");
  img.alt = camera.name + " live view";
  img.hidden = true;
  feed.append(img);
  feed.ondblclick = () => feed.requestFullscreen?.().catch(() => {});
  return { feed, img };
}

function featureButton(camera, key, label) {
  return action(label + ": " + (camera[key] ? "on" : "off"), async () => {
    await api("/cameras/" + camera.id + "/features", {
      method: "PATCH",
      body: JSON.stringify({ [key]: !camera[key] }),
    });
    await refresh(true);
  });
}

function ptzButton(camera, label, command) {
  const button = action(label, () => postJson("/cameras/" + camera.id + "/ptz", command));
  button.title = "ONVIF PTZ " + label;
  return button;
}

function removeCameraButton(camera) {
  return action("Remove", async () => {
    if (!confirm("Remove " + camera.name + "? Existing recordings stay until retention cleanup.")) {
      return;
    }
    await api("/cameras/" + camera.id, { method: "DELETE" });
    await refresh(true);
  });
}

// Viewers see video only; operators get feature/PTZ controls; admins can also remove cameras.
function buildControls(camera) {
  const controls = element("div", undefined, "cameraFoot");
  if (currentUser.role !== "viewer") {
    for (const [key, label] of CAMERA_FEATURES) controls.append(featureButton(camera, key, label));
    if (camera.kind === "ip") {
      for (const [label, command] of PTZ_COMMANDS)
        controls.append(ptzButton(camera, label, command));
    }
  }
  if (currentUser.role === "admin") controls.append(removeCameraButton(camera));
  return controls;
}

// Volatile values (status, FPS) are updated in place; anything that changes the controls
// rebuilds the card. Rebuilding everything every refresh would reconnect every live stream.
function cameraSignature(camera) {
  return JSON.stringify([
    camera.name,
    camera.kind,
    camera.recording,
    camera.motion,
    camera.ai,
    currentUser.role,
  ]);
}

function cameraMetaText(camera) {
  const parts = ["Recording: " + camera.recording_status, "AI: " + camera.ai_status];
  if (camera.status === "online" && camera.live_fps) parts.push(camera.live_fps + " fps");
  if (camera.decoder && camera.decoder !== "cpu") parts.push("GPU decode");
  return parts.join(" · ");
}

function buildCameraCard(camera) {
  const card = element("article", undefined, "camera");
  const { feed, img } = buildFeed(camera);
  const head = element("div", undefined, "cameraHead");
  const status = element("span", camera.status, "status");
  head.append(element("strong", camera.name), status);
  const meta = element("div", cameraMetaText(camera), "cameraMeta");
  card.append(feed, head, meta, buildControls(camera));
  return {
    card,
    status,
    meta,
    signature: cameraSignature(camera),
    session: sessionGeneration,
    feed: startFeed(camera.id, img, feed),
  };
}

const cameraCards = new Map(); // camera id -> card entry

function renderCameras() {
  const grid = $("#cameraGrid");
  $("#empty").hidden = cameras.length > 0;
  const wanted = [];
  for (const camera of cameras) {
    let entry = cameraCards.get(camera.id);
    if (
      entry &&
      (entry.signature !== cameraSignature(camera) || entry.session !== sessionGeneration)
    ) {
      stopFeed(entry.feed);
      entry = undefined;
    }
    if (!entry) {
      entry = buildCameraCard(camera);
      cameraCards.set(camera.id, entry);
    }
    entry.status.textContent = camera.status;
    entry.meta.textContent = cameraMetaText(camera);
    wanted.push(entry.card);
  }
  const ids = new Set(cameras.map((camera) => camera.id));
  for (const [id, entry] of cameraCards) {
    if (!ids.has(id)) {
      stopFeed(entry.feed);
      cameraCards.delete(id);
    }
  }
  const current = Array.from(grid.children);
  if (current.length !== wanted.length || current.some((node, i) => node !== wanted[i])) {
    grid.replaceChildren(...wanted);
  }
}

function updateCameraCounters() {
  const online = cameras.filter((camera) => camera.status === "online").length;
  $("#onlineCount").textContent = online + " / " + cameras.length;
  $("#recordCount").textContent = cameras.filter((camera) => camera.recording).length;
  $("#motionCount").textContent = cameras.filter((camera) => camera.motion).length;
}

// Devices tab: enroll, rotate, revoke and remove headless webcam agents.
// One-time device tokens are shown once, never logged or stored, and cleared on close/sign-out.
/* global $, api, postJson, element, action, notice, renderList, row, formatTime, refresh,
   currentUser, sessionGeneration */
"use strict";

const ENROLL_PROMPT =
  "Device name. Install/run the webcam agent only with the device owner’s authorization. " +
  "Running it auto-captures the first available configured webcam.";

// `version` is the session generation when the request started; a reply that arrives after
// sign-out or a new sign-in is discarded so its token is never displayed.
function showDeviceToken(result, version = sessionGeneration) {
  if (!currentUser || currentUser.role !== "admin" || sessionGeneration !== version) return;
  $("#agentToken").value = result.token;
  $("#agentTokenLabel").textContent =
    "Device: " +
    result.name +
    " · " +
    result.id +
    ". Save this one-time token as device.token on that device. Do not reuse it on another device.";
  $("#agentTokenDialog").showModal();
}

function clearDeviceToken() {
  $("#agentToken").value = "";
  $("#agentTokenLabel").textContent = "";
}

$("#closeAgentToken").onclick = () => {
  clearDeviceToken();
  $("#agentTokenDialog").close();
};
$("#agentTokenDialog").oncancel = clearDeviceToken;
$("#agentTokenDialog").onclose = clearDeviceToken;

$("#downloadAgentToken").onclick = () => {
  const blob = new Blob([$("#agentToken").value + "\n"], { type: "application/octet-stream" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "device.token";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

$("#enrollDevice").onclick = async () => {
  const name = prompt(ENROLL_PROMPT);
  if (!name?.trim()) return;
  const version = sessionGeneration;
  try {
    showDeviceToken(await postJson("/devices", { name: name.trim() }), version);
    await loadDevices();
  } catch (error) {
    notice(error.message);
  }
};

function confirmedAction(label, question, run) {
  return action(label, async () => {
    if (confirm(question)) await run();
  });
}

function deviceRow(device, version) {
  const info = element("div");
  const status =
    device.connection +
    " · " +
    device.status +
    " · Webcam index: " +
    (device.camera_index ?? "none");
  info.append(
    element("strong", device.name),
    element("p", status, "muted"),
    element(
      "small",
      device.last_seen
        ? "Last seen: " + formatTime(device.last_seen)
        : "Waiting for first connection",
    ),
  );
  const base = "/devices/" + device.id;
  return row(
    info,
    confirmedAction(
      "Rotate / reactivate",
      "Replace this device token and reactivate it? Its old token immediately stops working. " +
        "Update the device token file and restart the agent.",
      async () => {
        showDeviceToken(await postJson(base + "/rotate", {}), version);
        await loadDevices();
      },
    ),
    confirmedAction(
      "Revoke",
      "Revoke this device credential? Further uploads are rejected; the camera remains in the library.",
      async () => {
        await postJson(base + "/revoke", {});
        await loadDevices();
      },
    ),
    confirmedAction(
      "Remove",
      "Remove this device and its camera enrollment? Finalized recordings are retained. " +
        "The old credential will stop working.",
      async () => {
        await api(base, { method: "DELETE" });
        await loadDevices();
        await refresh(true);
      },
    ),
  );
}

async function loadDevices() {
  const version = sessionGeneration;
  const devices = await api("/devices");
  if (!currentUser || sessionGeneration !== version) return;
  renderList($("#deviceList"), devices, (device) => deviceRow(device, version));
}

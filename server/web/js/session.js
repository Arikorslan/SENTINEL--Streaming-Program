// Sign-in, sign-out and resetting every view when a session ends.
/* global $, api, clearSession, rememberSession, refresh, generation:writable, sessionGeneration:writable,
   currentUser:writable, cameras:writable, activeTab:writable */
"use strict";

const LISTS_CLEARED_ON_SIGN_OUT = [
  "cameraGrid",
  "recordingList",
  "eventList",
  "auditList",
  "sessionList",
  "logList",
  "targetList",
  "settingsHosts",
  "deploymentSettings",
  "recordingDiagnostics",
  "advancedSettings",
  "deviceList",
  "performanceStatus",
];
const ADMIN_ONLY_ELEMENTS = [
  "add",
  "firstCamera",
  "auditNav",
  "logsNav",
  "targetsNav",
  "settingsNav",
  "devicesNav",
  "allSessionsLabel",
];

function showPanel(tab) {
  document.querySelectorAll(".panel").forEach((panel) => (panel.hidden = panel.id !== tab));
  document
    .querySelectorAll("[data-tab]")
    .forEach((button) => button.classList.toggle("active", button.dataset.tab === tab));
}

// Clear credentials, private data and per-session UI state, then show the login form.
function showLogin() {
  sessionGeneration++;
  $("#agentTokenDialog").close();
  $("#agentToken").value = "";
  const settings = $("#settingsForm");
  delete settings.dataset.schema;
  settings.reset();
  $("#settingsMessage").textContent = "";
  $("#saveSettings").disabled = true;
  clearSession();
  currentUser = null;
  cameras = [];
  generation++;
  activeTab = "live";
  $("#shell").hidden = true;
  $("#login").hidden = false;
  $("#player").pause();
  $("#player").removeAttribute("src");
  for (const id of LISTS_CLEARED_ON_SIGN_OUT) $("#" + id).replaceChildren();
  showPanel("live");
  $("#pageTitle").textContent = "Live overview";
  $("#notice").hidden = true;
}

async function enter(user) {
  sessionGeneration++;
  currentUser = user;
  const admin = user.role === "admin";
  $("#login").hidden = true;
  $("#shell").hidden = false;
  $("#identity").textContent = user.username + " · " + user.role;
  for (const id of ADMIN_ONLY_ELEMENTS) $("#" + id).hidden = !admin;
  document.querySelectorAll(".adminAction").forEach((node) => (node.hidden = !admin));
  $("#allSessions").checked = false;
  await refresh(true);
}

$("#loginForm").onsubmit = async (event) => {
  event.preventDefault();
  const credentials = Object.fromEntries(new FormData(event.target));
  try {
    const result = await api("/login", { method: "POST", body: JSON.stringify(credentials) });
    await rememberSession(result);
    await enter(result);
    event.target.reset();
  } catch (error) {
    $("#loginError").textContent = error.message;
  }
};

$("#logout").onclick = async () => {
  try {
    await api("/logout", { method: "POST" });
  } finally {
    showLogin();
  }
};

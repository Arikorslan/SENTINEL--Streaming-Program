// Tab navigation, periodic refresh and start-up. Loaded last.
/* global $, api, notice, enter, showLogin, showPanel, renderCameras, updateCameraCounters,
   loadRecordings, loadRecordingDiagnostics, loadActivity, loadSessions, loadLogs, loadTargets,
   loadDevices, loadSettings, isAdmin, REFRESH_INTERVAL_MS, currentUser,
   cameras:writable, activeTab:writable, refreshBusy:writable */
"use strict";

const TAB_TITLES = {
  live: "Live overview",
  recordings: "Recording library",
  events: "Activity & alerts",
  audit: "Audit log",
  sessions: "Active sessions",
  logs: "System logs",
  targets: "Allowed hosts",
  settings: "Settings",
  devices: "Devices / webcam agents",
};

// Data each tab reloads on refresh. Settings are loaded explicitly so unsaved edits survive.
const TAB_LOADERS = {
  recordings: loadRecordings,
  events: () => loadActivity("events"),
  audit: () => loadActivity("audit"),
  sessions: loadSessions,
  logs: loadLogs,
  targets: loadTargets,
  devices: loadDevices,
};

async function refreshCameras(force) {
  const next = await api("/cameras");
  if (!currentUser) return;
  const changed = JSON.stringify(next) !== JSON.stringify(cameras);
  cameras = next;
  updateCameraCounters();
  if (changed || force) renderCameras();
}

// Refresh the camera list and the active tab. Overlapping refreshes are skipped.
async function refresh(force = false) {
  if (!currentUser || refreshBusy) return;
  refreshBusy = true;
  try {
    await refreshCameras(force);
    const loader = TAB_LOADERS[activeTab];
    if (loader && currentUser) await loader();
  } catch (error) {
    notice(error.message);
  } finally {
    refreshBusy = false;
  }
}

async function openTab(tab) {
  activeTab = tab;
  showPanel(tab);
  $("#pageTitle").textContent = TAB_TITLES[tab];
  $("#player").pause();
  try {
    if (tab === "settings") await loadSettings();
    await refresh(true);
  } catch (error) {
    notice(error.message);
  }
}

document.querySelectorAll("[data-tab]").forEach((button) => {
  button.onclick = () => openTab(button.dataset.tab);
});

$("#refreshTab").onclick = async () => {
  $("#refreshTab").disabled = true;
  try {
    if (activeTab === "settings") {
      if (confirm("Discard unsaved edits and reload Settings?")) await loadSettings();
    } else {
      await refresh(true);
      if (activeTab === "recordings" && isAdmin()) await loadRecordingDiagnostics();
    }
  } catch (error) {
    notice(error.message);
  } finally {
    $("#refreshTab").disabled = false;
  }
};

setInterval(() => {
  refresh();
  $("#clock").textContent = new Date().toLocaleString();
}, REFRESH_INTERVAL_MS);

api("/me")
  .then(enter)
  .catch(() => showLogin());

// Administrator lists: sessions, application logs, approved hosts and data clearing.
/* global $, api, postJson, element, action, notice, renderList, row, formatTime, showLogin, refresh,
   currentUser */
"use strict";

const CLEAR_CONFIRMATION_PHRASES = {
  logs: "CLEAR LOGS",
  events: "CLEAR ACTIVITY",
  recordings: "DELETE RECORDINGS",
};

// ---- Sessions ----------------------------------------------------------------------------------

function sessionRow(session) {
  const lastActive = session.last_seen ? formatTime(session.last_seen) : "Unknown";
  const info = element("div");
  info.append(
    element("strong", session.username + (session.is_current ? " · This session" : "")),
    element("p", session.user_agent || "Older session / device unknown", "muted"),
    element("small", "Last active: " + lastActive + " · Expires: " + formatTime(session.expires)),
  );
  const label = session.is_current ? "Sign out this session" : "Revoke session";
  return row(
    info,
    action(label, async () => {
      await api("/sessions/" + session.session_id, { method: "DELETE" });
      if (session.is_current) showLogin();
      else await loadSessions();
    }),
  );
}

async function loadSessions() {
  const query = $("#allSessions").checked ? "?all_users=true" : "";
  const sessions = await api("/sessions" + query);
  if (!currentUser) return;
  renderList($("#sessionList"), sessions, sessionRow);
}

$("#allSessions").onchange = () => loadSessions().catch((error) => notice(error.message));

$("#revokeOthers").onclick = async () => {
  try {
    const result = await postJson("/sessions/revoke-others", {});
    notice("Signed out " + result.revoked + " other session(s).");
    await loadSessions();
  } catch (error) {
    notice(error.message);
  }
};

// ---- Logs --------------------------------------------------------------------------------------

function logRow(entry) {
  const info = element("div");
  info.append(
    element("strong", entry.level + " · " + entry.event),
    element("p", JSON.stringify(entry), "logDetail"),
  );
  return row(info);
}

async function loadLogs() {
  const entries = await api("/logs");
  if (!currentUser) return;
  renderList($("#logList"), entries, logRow);
}

// ---- Approved camera hosts ---------------------------------------------------------------------

// Shared by the Allowed hosts tab and the Settings tab.
function forgetTargetButton(target, warning, reload) {
  return action("Forget approval", async () => {
    if (!confirm("Forget " + target.target + ":" + target.port + warning)) return;
    await api("/camera-targets/" + target.id, { method: "DELETE" });
    await reload();
  });
}

async function loadTargets() {
  const result = await api("/camera-targets");
  if (!currentUser) return;
  $("#configuredTargets").textContent =
    "Configured hosts: " +
    (result.configured_hosts.join(", ") || "None") +
    " · Configured networks: " +
    result.configured_networks.join(", ");
  renderList($("#targetList"), result.saved, (target) =>
    row(
      element("strong", target.target + ":" + target.port),
      element("small", "Approved by " + target.approved_by),
      forgetTargetButton(
        target,
        " for future enrollment? Existing cameras are not stopped.",
        loadTargets,
      ),
    ),
  );
}

// ---- Clear stored data -------------------------------------------------------------------------

// Requires typing an exact phrase. Security audit history is never cleared.
async function clearStoredData(button) {
  const kind = button.dataset.kind;
  const phrase = CLEAR_CONFIRMATION_PHRASES[kind];
  const answer = prompt(
    "Permanently clear " +
      kind +
      "? Security audit history is retained. In-progress recordings " +
      "are not deleted, and new data can appear. Type " +
      phrase +
      " to confirm:",
  );
  if (answer !== phrase) return;
  button.disabled = true;
  try {
    const result = await postJson("/maintenance/" + kind, { confirmation: phrase });
    const message = result.message + " Deleted: " + result.deleted + "; failed: " + result.failed;
    notice(message);
    $("#maintenanceMessage").textContent = message;
    await refresh(true);
  } catch (error) {
    notice(error.message);
  } finally {
    button.disabled = false;
  }
}

document.querySelectorAll(".clearData").forEach((button) => {
  button.onclick = () => clearStoredData(button);
});

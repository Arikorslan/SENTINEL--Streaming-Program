// Admin Settings tab: schema-driven fields, saving, deployment summary and host approvals.
/* global $, api, postJson, element, renderList, row, forgetTargetButton, currentUser, generation */
"use strict";

const SAVE_SETTINGS_WARNING =
  "Apply shared settings? Lower quota/retention can permanently delete old recordings on the next " +
  "cleanup. Network changes affect future enrollment. RESTART fields may change access or execute " +
  "trusted local FFmpeg/model files after restart. Existing sessions/camera features stay unchanged.";

function inputTypeFor(spec) {
  if (spec.type === "boolean") return "checkbox";
  if (spec.type === "integer" || spec.type === "number") return "number";
  return "text";
}

// Build an input for a setting that has no hand-written field in index.html.
function buildSettingField(key, spec, restartRequired) {
  const label = element("label", key.replaceAll("_", " ") + (restartRequired ? " · RESTART" : ""));
  if (spec.type === "boolean") label.classList.add("checks");
  const field = element(spec.enum ? "select" : spec.type === "array" ? "textarea" : "input");
  field.name = key;
  if (spec.enum) {
    for (const option of spec.enum) field.append(new Option(String(option), String(option)));
  } else if (spec.type === "array") {
    field.rows = 3;
  } else {
    field.type = inputTypeFor(spec);
    if (spec.minimum !== undefined) field.min = spec.minimum;
    if (spec.maximum !== undefined) field.max = spec.maximum;
    if (spec.type === "number") field.step = "0.001";
    if (spec.maxLength) field.maxLength = spec.maxLength;
  }
  label.append(field);
  return label;
}

// Group generated fields into collapsible sections.
function renderGeneratedFields(schema, restartFields) {
  const container = $("#advancedSettings");
  const form = $("#settingsForm");
  const sections = {};
  container.replaceChildren();
  for (const [key, spec] of Object.entries(schema)) {
    if (form.elements[key]) continue;
    const name = spec.section || "Advanced settings";
    if (!sections[name]) {
      const box = element("details");
      box.append(element("summary", name));
      box.open = name.includes("networks");
      container.append(box);
      sections[name] = box;
    }
    sections[name].append(buildSettingField(key, spec, restartFields.includes(key)));
    if (spec.description) sections[name].append(element("p", spec.description, "hint"));
  }
}

function fillSettingValues(values) {
  const form = $("#settingsForm");
  for (const [key, value] of Object.entries(values)) {
    const field = form.elements[key];
    if (field.type === "checkbox") field.checked = value;
    else field.value = Array.isArray(value) ? value.join("\n") : value;
  }
}

// Read-only deployment values plus values currently active until restart.
function renderDeploymentSummary(result) {
  const active = Object.entries(result.active_restart || {}).map(([key, value]) => [
    "active_" + key,
    value,
  ]);
  const entries = Object.entries({ ...result.deployment, ...Object.fromEntries(active) });
  renderList($("#deploymentSettings"), entries, ([key, value]) =>
    row(
      element("strong", key.replaceAll("_", " ")),
      element("span", Array.isArray(value) ? value.join(", ") : String(value)),
    ),
  );
}

async function loadSettings() {
  $("#saveSettings").disabled = true;
  const version = generation;
  try {
    const result = await api("/settings");
    if (!currentUser || generation !== version) return;
    const schema = result.schema || {};
    renderGeneratedFields(schema, result.restart_fields);
    fillSettingValues(result.values);
    $("#settingsForm").dataset.schema = JSON.stringify(schema);
    $("#settingsMessage").textContent =
      result.notes + " Pending restart: " + (result.restart_pending.join(", ") || "None");
    renderDeploymentSummary(result);
    $("#saveSettings").disabled = false;
    await loadSettingsHosts();
  } catch (error) {
    $("#settingsMessage").textContent = error.message;
  }
}

function settingValue(field, spec) {
  if (spec.type === "boolean") return field.checked;
  if (spec.type === "array") {
    return field.value
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
  }
  if (spec.type === "integer" || spec.type === "number") return Number(field.value);
  return field.value;
}

function collectSettings(form) {
  const schema = JSON.parse(form.dataset.schema || "{}");
  const data = {};
  for (const [key, spec] of Object.entries(schema))
    data[key] = settingValue(form.elements[key], spec);
  return data;
}

$("#reloadSettings").onclick = loadSettings;

$("#settingsForm").onsubmit = async (event) => {
  event.preventDefault();
  if (!confirm(SAVE_SETTINGS_WARNING)) return;
  const data = collectSettings(event.target);
  $("#saveSettings").disabled = true;
  try {
    const saved = await api("/settings", { method: "PUT", body: JSON.stringify(data) });
    if (!currentUser) return;
    $("#settingsMessage").textContent =
      "Saved. Pending restart: " +
      (saved.restart_pending.join(", ") || "None") +
      ". Reload Settings to review active values.";
  } catch (error) {
    $("#settingsMessage").textContent = error.message;
  } finally {
    if (currentUser) $("#saveSettings").disabled = false;
  }
};

// ---- Host approvals inside Settings ------------------------------------------------------------

async function loadSettingsHosts() {
  const version = generation;
  const result = await api("/camera-targets");
  if (!currentUser || version !== generation) return;
  renderList($("#settingsHosts"), result.saved, (target) =>
    row(
      element("strong", target.target + ":" + target.port),
      forgetTargetButton(target, "? Existing cameras will keep running.", loadSettingsHosts),
    ),
  );
}

$("#approveHostForm").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target;
  $("#approveHostButton").disabled = true;
  $("#hostMessage").textContent = "";
  try {
    const check = await postJson("/camera-targets/check", {
      name: "Approval check",
      host: form.elements.target.value,
      port: Number(form.elements.port.value),
    });
    if (!currentUser) return;
    const question =
      "Approve " +
      check.target +
      " on RTSP port " +
      check.port +
      "? Only approve trusted destinations you are authorized to access.";
    if (!confirm(question)) {
      $("#hostMessage").textContent = "Cancelled; no approval saved.";
      return;
    }
    await postJson("/camera-targets/approve", {
      target: check.target,
      port: check.port,
      confirmed: true,
    });
    $("#hostMessage").textContent = "Host approved.";
    await loadSettingsHosts();
  } catch (error) {
    $("#hostMessage").textContent = error.message;
  } finally {
    $("#approveHostButton").disabled = false;
  }
};

// ---- Performance / GPU status ------------------------------------------------------------------

function performanceRows(report) {
  const yes = (value) => (value ? "yes" : "no");
  const encoder = report.encoder;
  const probed = encoder.probed.length
    ? encoder.probed.map((item) => item.encoder + ": " + yes(item.available)).join(", ")
    : "none tested";
  return [
    [
      "System",
      `${report.system.platform} · ${report.system.cpu_count} CPU threads · OpenCV ` +
        `${report.system.opencv_version} · FFmpeg backend: ${report.system.ffmpeg_backend}`,
    ],
    [
      "Video decoding",
      `Setting: ${report.decode.setting} · GPU-decoded cameras: ${report.decode.gpu_cameras}`,
    ],
    [
      "Recording encoder",
      `${encoder.active} (${encoder.hardware ? "GPU" : "CPU"}) · setting: ${encoder.requested}` +
        ` · tested: ${probed}`,
    ],
    [
      "AI detection",
      `Device: ${report.ai.device} · half precision: ${yes(report.ai.half_precision)} · ` +
        `image size: ${report.ai.image_size}`,
    ],
    [
      "Live streaming",
      `${report.live.active_streams} / ${report.live.max_streams} streams · up to ` +
        `${report.live.max_fps} fps · ${report.live.preview} · JPEG ${report.live.jpeg_quality}`,
    ],
    ...report.cameras.map((camera) => [
      camera.name,
      `${camera.status} · decoder: ${camera.decoder} · camera ${camera.source_fps} fps · live ` +
        `${camera.live_fps} fps · recording ${camera.processing_fps} fps` +
        (camera.watched ? " · being watched" : ""),
    ]),
  ];
}

async function loadPerformance() {
  const version = generation;
  const report = await api("/performance");
  if (!currentUser || generation !== version) return;
  renderList($("#performanceStatus"), performanceRows(report), ([key, value]) =>
    row(element("strong", key), element("span", value)),
  );
}

$("#checkPerformance").onclick = async () => {
  $("#checkPerformance").disabled = true;
  try {
    await loadPerformance();
  } catch (error) {
    $("#performanceStatus").replaceChildren(element("p", error.message));
  } finally {
    $("#checkPerformance").disabled = false;
  }
};

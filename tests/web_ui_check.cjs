// Browser-module checks without a real browser: run with `node tests/web_ui_check.cjs`.
// Each module is executed in an isolated VM context with minimal DOM stubs.
"use strict";
const fs = require("fs");
const vm = require("vm");
const assert = require("assert/strict");

function stubElement() {
  return {
    value: "",
    textContent: "",
    hidden: false,
    disabled: false,
    opened: 0,
    dataset: {},
    elements: {},
    showModal() {
      this.opened++;
    },
    close() {
      this.onclose?.();
    },
    reset() {},
  };
}

function loadModule(name, globals) {
  const elements = {};
  const context = vm.createContext({
    $: (selector) => (elements[selector] ??= stubElement()),
    document: { querySelectorAll: () => [] },
    ...globals,
  });
  vm.runInContext(fs.readFileSync(`server/web/js/${name}.js`, "utf8"), context);
  return { context, $: context.$ };
}

async function cameraApprovalFlows() {
  // [approval needed, owner accepts] → expected API calls
  for (const [needed, accepted, expectedCalls] of [
    [true, false, 1],
    [true, true, 3],
    [false, false, 2],
  ]) {
    const calls = [];
    const prompts = [];
    class FormData extends Map {
      constructor() {
        super(
          Object.entries({
            name: "Cloud",
            rtsp_url: "rtsp://camera.example:8554/live?token=PRIVATE",
            port: "8554",
            onvif_port: "80",
            usb_index: "0",
          }),
        );
      }
    }
    const postJson = async (path, body) => {
      calls.push([path, body]);
      return path.endsWith("/check")
        ? { approval_required: needed, target: "camera.example", port: 8554 }
        : { approved: true };
    };
    const { $ } = loadModule("cameras", {
      FormData,
      postJson,
      confirm: (text) => (prompts.push(text), accepted),
      refresh: async () => {},
    });
    await $("#cameraForm").onsubmit({ preventDefault() {}, target: { reset() {} } });
    assert.equal(calls.length, expectedCalls);
    assert.equal($("#saveCamera").disabled, false);
    assert.ok(
      prompts.every((text) => !text.includes("PRIVATE")),
      "credentials leaked into prompt",
    );
    if (needed && accepted) {
      // Objects come from another VM realm, so compare their JSON form.
      assert.equal(
        JSON.stringify(calls[1]),
        JSON.stringify([
          "/camera-targets/approve",
          { target: "camera.example", port: 8554, confirmed: true },
        ]),
      );
    }
    if (needed && !accepted) assert.match($("#cameraError").textContent, /Cancelled/);
  }
  console.log("Camera form: cancel, confirm and already-allowed flows passed.");
}

function deviceTokenHandling() {
  const { context, $ } = loadModule("devices", {
    currentUser: { role: "admin" },
    sessionGeneration: 1,
  });
  vm.runInContext("showDeviceToken({name:'Test',id:'test-id',token:'TEST-ONLY'},1)", context);
  assert.equal($("#agentToken").value, "TEST-ONLY");
  assert.equal($("#agentTokenDialog").opened, 1);
  $("#closeAgentToken").onclick();
  assert.equal($("#agentToken").value, "", "token not cleared on close");

  vm.runInContext("sessionGeneration = 2", context);
  vm.runInContext("showDeviceToken({name:'Late',id:'late',token:'LATE-TEST'},1)", context);
  assert.equal($("#agentToken").value, "", "stale response displayed a token");

  vm.runInContext("currentUser = null", context);
  vm.runInContext("showDeviceToken({name:'Out',id:'late',token:'LATE-TEST'},2)", context);
  assert.equal($("#agentToken").value, "", "token displayed after sign-out");
  assert.equal($("#agentTokenDialog").opened, 1);
  console.log("Device token: close clearing, stale and signed-out response rejection passed.");
}

function apiErrorMessages() {
  const { context } = loadModule("core", {
    sessionStorage: { getItem: () => null, removeItem() {} },
  });
  const message = (detail) =>
    vm.runInContext(`errorMessage(${JSON.stringify({ detail })})`, context);
  assert.equal(message("Plain"), "Plain");
  assert.equal(message([{ msg: "a" }, { msg: "b" }]), "a; b");
  assert.equal(message({ message: "Nested" }), "Nested");
  assert.equal(message(undefined), "Please check the supplied values.");
  console.log("API error messages passed.");
}

function mjpegParsing() {
  const { context } = loadModule("live", { TextDecoder, Uint8Array });
  const part = (bytes) =>
    Buffer.concat([
      Buffer.from(
        `--sentinel-frame\r\nContent-Type: image/jpeg\r\nContent-Length: ${bytes.length}\r\n\r\n`,
      ),
      Buffer.from(bytes),
      Buffer.from("\r\n"),
    ]);
  // Bodies deliberately contain CRLF sequences and boundary-like bytes.
  const bodies = [
    [0xff, 0xd8, 13, 10, 13, 10, 0xff, 0xd9],
    Array.from(Buffer.from("--sentinel-frame")),
    [7],
  ];
  const stream = Buffer.concat(bodies.map(part));
  // Every split point, including mid-header and mid-body, must yield the same frames.
  for (let size = 1; size <= stream.length; size++) {
    const parser = vm.runInContext("new MjpegParser()", context);
    const frames = [];
    for (let i = 0; i < stream.length; i += size) {
      frames.push(...parser.push(new Uint8Array(stream.subarray(i, i + size))));
    }
    assert.equal(
      JSON.stringify(frames.map((frame) => Array.from(frame))),
      JSON.stringify(bodies),
      `split size ${size}`,
    );
  }
  const missing = vm.runInContext("new MjpegParser()", context);
  assert.throws(() =>
    missing.push(new Uint8Array(Buffer.from("--x\r\nContent-Type: a\r\n\r\nzz"))),
  );
  const huge = vm.runInContext("new MjpegParser(10)", context);
  assert.throws(() => huge.push(new Uint8Array(Buffer.from("--x\r\nContent-Length: 11\r\n\r\n"))));
  const garbage = vm.runInContext("new MjpegParser()", context);
  assert.throws(() => garbage.push(new Uint8Array(5000)));
  console.log("MJPEG stream parsing: all chunk splits and malformed parts passed.");
}

// Regression (0.3.0): cards are built before they are attached to the grid. A feed started on a
// detached image must wait, start fetching once attached, and end when stopped.
async function liveFeedStartsBeforeAttach() {
  const calls = [];
  const jpeg = new Uint8Array([0xff, 0xd8, 0xff, 0xd9]);
  const { context } = loadModule("live", {
    TextDecoder,
    Uint8Array,
    setTimeout,
    setInterval,
    clearInterval,
    AbortController,
    Blob,
    URL: { createObjectURL: () => "blob:frame", revokeObjectURL: () => {} },
    document: { hidden: false, querySelectorAll: () => [] },
    currentUser: { username: "admin", role: "admin" },
    activeTab: "live",
    sessionGeneration: 1,
    showLogin: () => calls.push("login"),
    authenticatedFetch: async (path) => {
      calls.push(path.split("/").pop());
      if (path.endsWith("/stream")) return { status: 404, ok: false, body: null };
      return { status: 200, ok: true, arrayBuffer: async () => jpeg.buffer };
    },
  });
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const img = { isConnected: false, hidden: true, dataset: {}, src: "" };
  const feed = context.startFeed("cam1", img, {});
  await wait(400);
  assert.equal(calls.length, 0, "a detached feed must not fetch");
  img.isConnected = true;
  await wait(900);
  assert.equal(calls[0], "stream", "an attached feed tries the MJPEG stream first");
  assert.ok(calls.includes("snapshot"), "falls back to snapshots when streaming is unsupported");
  assert.equal(img.src, "blob:frame");
  assert.equal(img.hidden, false);
  context.stopFeed(feed);
  await wait(500);
  const settled = calls.length;
  await wait(600);
  assert.equal(calls.length, settled, "a stopped feed must stop fetching");
  assert.ok(!calls.includes("login"));
  console.log("Live feed: waits while detached, starts when attached, stops when stopped passed.");
}

(async () => {
  await cameraApprovalFlows();
  deviceTokenHandling();
  apiErrorMessages();
  mjpegParsing();
  await liveFeedStartsBeforeAttach();
})().catch((error) => {
  console.error(error);
  process.exit(1);
});

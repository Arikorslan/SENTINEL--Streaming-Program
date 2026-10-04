// Shared browser state, authenticated API access and small DOM helpers.
// Loaded first; every other script may use these globals.
/* global showLogin */
"use strict";

const $ = (selector) => document.querySelector(selector);
const TOKEN_STORAGE_KEY = "sentinel.tab-session";
const REFRESH_INTERVAL_MS = 5000;

// Shared session state. Other modules reassign these, so they are `let`, not `const`.
/* eslint prefer-const: "off" */
let currentUser = null;
let cameras = [];
let activeTab = "live";
let generation = 0; // Incremented when a session ends; guards late responses.
let sessionGeneration = 0; // Incremented on every sign-in/sign-out; guards late responses.
let refreshBusy = false;
let sessionToken = "";
let videoBlobUrl = null;

// Bearer fallback for browsers that block the session cookie (tab-scoped only).
function restoreTabSession() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(TOKEN_STORAGE_KEY) || "null");
    if (saved && typeof saved.token === "string" && saved.expires > Date.now()) {
      sessionToken = saved.token;
    } else {
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Storage can be unavailable in private/locked-down browsers.
  }
}

function clearSession() {
  sessionToken = "";
  try {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Nothing stored.
  }
  releaseVideoBlob();
}

function releaseVideoBlob() {
  if (videoBlobUrl) {
    URL.revokeObjectURL(videoBlobUrl);
    videoBlobUrl = null;
  }
}

async function rememberSession(result) {
  sessionToken = result.token;
  try {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Nothing stored.
  }
  let cookieWorks = false;
  try {
    cookieWorks = (await fetch("/api/me", { credentials: "same-origin" })).ok;
  } catch {
    // Treated as a blocked cookie.
  }
  if (cookieWorks) return;
  try {
    const expires = Date.now() + result.expires_in * 1000;
    sessionStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify({ token: sessionToken, expires }));
  } catch {
    // The in-memory token still works for this page.
  }
}

function authenticatedFetch(url, options = {}) {
  const auth = sessionToken ? { Authorization: "Bearer " + sessionToken } : {};
  return fetch(url, {
    credentials: "same-origin",
    ...options,
    headers: { ...options.headers, ...auth },
  });
}

function errorMessage(body) {
  const detail = body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join("; ");
  return detail?.message || "Please check the supplied values.";
}

// JSON API call. A 401 outside the login request returns the user to sign-in.
async function api(path, options = {}) {
  const response = await authenticatedFetch("/api" + path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Sentinel-Client": "1", ...options.headers },
  });
  if (!response.ok) {
    let body;
    try {
      body = await response.json();
    } catch {
      body = { detail: "Request failed" };
    }
    if (response.status === 401 && path !== "/login") showLogin();
    throw new Error(errorMessage(body));
  }
  return response.status === 204 ? null : response.json();
}

function postJson(path, data) {
  return api(path, { method: "POST", body: JSON.stringify(data) });
}

function notice(message) {
  $("#notice").textContent = message;
  $("#notice").hidden = false;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

// Button that disables itself while its async callback runs and reports failures.
function action(label, callback) {
  const button = element("button", label);
  button.onclick = async () => {
    button.disabled = true;
    try {
      await callback();
    } catch (error) {
      notice(error.message);
    } finally {
      button.disabled = false;
    }
  };
  return button;
}

function listEmpty(container) {
  container.append(element("p", "Nothing here yet.", "muted"));
}

// Replace a list's contents with one row per item, or an empty-state message.
function renderList(container, items, buildRow) {
  container.replaceChildren();
  if (!items.length) listEmpty(container);
  for (const item of items) container.append(buildRow(item));
}

function row(...children) {
  const node = element("div", undefined, "row");
  node.append(...children);
  return node;
}

function formatTime(seconds) {
  return new Date(seconds * 1000).toLocaleString();
}

function cameraName(id) {
  return (
    cameras.find((camera) => camera.id === id)?.name || "Removed camera · " + (id || "").slice(0, 8)
  );
}

function isAdmin() {
  return currentUser?.role === "admin";
}

restoreTabSession();

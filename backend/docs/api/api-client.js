// Find My Co-worker: tiny API helper for the frontend.
// Copy this file into your project (for example src/api.js) and import from it.
//
//   import { api, upload, downloadUrl, connectLive, ApiError } from "./api";
//
//   const me = await api("/api/auth/me/");
//   await api("/api/projects/42/apply/", { method: "POST", body: { cover_note: "Hi", quoted_amount: "90000" } });
//
// It takes care of the four things every call needs:
//   1. sending the sign-in cookies        (credentials: "include")
//   2. the CSRF header on POST/PATCH/PUT/DELETE
//   3. refreshing the session once when a call answers 401
//   4. turning error responses into one readable message (error.message)

// Leave empty ("") if your dev server proxies /api to the backend (recommended, see API_GUIDE.md).
// Otherwise put the backend address here, for example "http://localhost:8000".
export const API_BASE = "";

const SAFE_METHODS = ["GET", "HEAD", "OPTIONS"];

export class ApiError extends Error {
  constructor(status, data) {
    super(readableMessage(status, data));
    this.status = status; // 400, 401, 403, 404, 429 ...
    this.data = data; // the raw error body, e.g. { detail: "..." } or { field: ["..."] }
    this.fieldErrors = data && typeof data === "object" && !data.detail ? data : {};
  }
}

function readableMessage(status, data) {
  if (status === 429) return "Too many attempts. Please wait a minute and try again.";
  if (!data || typeof data !== "object") return `Something went wrong (${status}).`;
  if (typeof data.detail === "string") return data.detail;
  const parts = [];
  for (const [field, messages] of Object.entries(data)) {
    const text = Array.isArray(messages) ? messages.join(" ") : String(messages);
    parts.push(field === "non_field_errors" ? text : `${field}: ${text}`);
  }
  return parts.join("\n") || `Something went wrong (${status}).`;
}

function getCookie(name) {
  const match = document.cookie.split("; ").find((row) => row.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=")[1]) : "";
}

async function csrfToken() {
  if (!getCookie("csrftoken")) {
    await fetch(`${API_BASE}/api/auth/csrf/`, { credentials: "include" });
  }
  return getCookie("csrftoken");
}

let refreshInFlight = null;

async function refreshSession() {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const response = await fetch(`${API_BASE}/api/auth/refresh/`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRFToken": await csrfToken() },
      });
      return response.ok;
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function readBody(response) {
  if (response.status === 204) return null;
  const type = response.headers.get("content-type") || "";
  return type.includes("application/json") ? response.json() : response.blob();
}

// Main helper. options: { method, body (plain object, sent as JSON), form (FormData, for uploads) }
export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = {};
  let payload;
  if (!SAFE_METHODS.includes(method)) headers["X-CSRFToken"] = await csrfToken();
  if (options.form) {
    payload = options.form; // the browser sets the multipart Content-Type itself
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(options.body);
  }
  const response = await fetch(`${API_BASE}${path}`, { method, headers, body: payload, credentials: "include" });
  const isAuthCall = path.startsWith("/api/auth/");
  if (response.status === 401 && !isAuthCall && !options.alreadyRetried) {
    if (await refreshSession()) return api(path, { ...options, alreadyRetried: true });
  }
  const data = await readBody(response);
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

// File uploads: pass a plain object; File/Blob values become file fields.
//   await upload("/api/conversations/7/messages/", { body: "Sketch", attachment: fileInput.files[0] });
export function upload(path, fields) {
  const form = new FormData();
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null) form.append(key, value);
  }
  return api(path, { method: "POST", form });
}

// File downloads (invoices, attachments, evidence): use the URL in a link or window.open.
// The browser sends the cookie automatically.
//   <a href={downloadUrl(`/api/billing/invoices/${id}/pdf/`)} target="_blank">Download invoice</a>
export function downloadUrl(path) {
  return `${API_BASE}${path}`;
}

// Live updates over a WebSocket. onEvent receives { type, payload } where type is
// "notification", "message" or "conversation". Reconnects automatically.
//   const live = connectLive((event) => console.log(event.type, event.payload));
//   live.subscribe(conversationId);   // when the user opens a chat created after connecting
//   live.close();                     // on sign-out
export function connectLive(onEvent) {
  const base = API_BASE || window.location.origin;
  const url = `${base.replace(/^http/, "ws")}/ws/`;
  let socket;
  let pingTimer;
  let closedByUs = false;

  function open() {
    socket = new WebSocket(url);
    socket.onopen = () => {
      pingTimer = setInterval(() => socket.send(JSON.stringify({ type: "ping" })), 25000);
    };
    socket.onmessage = (message) => {
      const event = JSON.parse(message.data);
      if (event.type !== "pong") onEvent(event);
    };
    socket.onclose = (closing) => {
      clearInterval(pingTimer);
      const signedOut = closing.code === 4401;
      if (!closedByUs && !signedOut) setTimeout(open, 3000);
    };
  }

  open();
  return {
    subscribe(conversationId) {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "subscribe", conversation_id: conversationId }));
      }
    },
    close() {
      closedByUs = true;
      socket.close();
    },
  };
}

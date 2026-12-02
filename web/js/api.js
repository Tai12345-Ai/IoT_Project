import { toast } from "./util.js";

export const store = { user: null, room: "R101", twin: null, listeners: new Set(), onUnauthorized: () => {} };

export async function api(path, { method = "GET", body, quiet = false } = {}) {
  const response = await fetch("/api/v1" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401 && path !== "/auth/login") store.onUnauthorized();
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data?.detail === "string" ? data.detail : `Lỗi ${response.status}`;
    if (!quiet) toast(detail, true);
    throw new Error(detail);
  }
  return data;
}

let socket = null;
let retry = null;

export function connect(onState) {
  disconnect();
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${scheme}://${location.host}/ws`);
  socket.onopen = () => onState(true);
  socket.onmessage = (event) => {
    const { type, data } = JSON.parse(event.data);
    if (type === "twin.update") store.twin = data;
    store.listeners.forEach((listener) => listener(type, data));
  };
  socket.onclose = (event) => {
    onState(false);
    if (event.code === 4401) return store.onUnauthorized();
    retry = setTimeout(() => connect(onState), 2000);
  };
}

export function disconnect() {
  clearTimeout(retry);
  if (!socket) return;
  socket.onclose = null;
  socket.close();
  socket = null;
}

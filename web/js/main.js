import { api, connect, disconnect, store } from "./api.js";
import { $, $$, set, html, toast, SEVERITY } from "./util.js";
import overview from "./overview.js";
import history from "./history.js";
import logs from "./logs.js";
import insights from "./insights.js";
import config from "./config.js";

const views = { overview, history, logs, insights, config };
let cleanup = null;
let visit = 0;

function show(loggedIn) {
  $("#login").hidden = loggedIn;
  $("#app").hidden = !loggedIn;
}

function leave() {
  cleanup?.();
  cleanup = null;
  store.listeners.clear();
}

function notify(type, data) {
  if (type === "alert.opened") toast(`${SEVERITY[data.severity]}: ${data.message}`, data.severity === "critical");
}

async function route() {
  if (!store.user) return;
  let name = location.hash.slice(1) || "overview";
  if (!views[name] || (name === "config" && store.user.role !== "admin")) name = "overview";
  $$("#tabs a").forEach((a) => a.classList.toggle("on", a.hash === "#" + name));
  const current = ++visit;
  leave();
  store.listeners.add(notify);
  set($("#view"), html`<p class="muted">Đang tải…</p>`);
  const host = document.createElement("div");
  $("#view").replaceChildren(host);
  const dispose = await views[name](host);
  if (current === visit) cleanup = dispose;
  else dispose?.();
}

async function start(user) {
  store.user = user;
  $("#who").textContent = `${user.username} (${user.role})`;
  $$("[data-admin]").forEach((el) => { el.hidden = user.role !== "admin"; });
  show(true);
  store.twin = await api(`/rooms/${store.room}/twin`);
  connect((up) => {
    $("#link").textContent = up ? "● trực tuyến" : "✕ mất kết nối";
    $("#link").className = "badge " + (up ? "good" : "critical");
  });
  await route();
}

store.onUnauthorized = () => {
  store.user = null;
  disconnect();
  leave();
  show(false);
};

window.addEventListener("hashchange", route);

$("#logout").onclick = async () => {
  await api("/auth/logout", { method: "POST" });
  store.onUnauthorized();
};

$("#login-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target;
  try {
    const body = Object.fromEntries(new FormData(form));
    const user = await api("/auth/login", { method: "POST", quiet: true, body });
    form.reset();
    $("#login-error").textContent = "";
    await start(user);
  } catch (error) {
    $("#login-error").textContent = error.message;
  }
};

api("/auth/me", { quiet: true }).then(start, () => show(false));

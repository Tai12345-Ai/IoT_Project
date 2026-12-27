import { api, store } from "./api.js";
import { $, $$, set, html, num, time, MODES, METRICS, QUALITY, SEVERITY, SYNC, CMD, co2Level } from "./util.js";

const OCCUPANCY = { occupied: "● Có người", vacant: "○ Trống", unknown: "? Chưa rõ" };
const NAMES = { light: "Đèn", fan: "Quạt" };

const show = (zone, metric) => {
  const r = zone.reported[metric];
  if (!r) return "–";
  const note = QUALITY[r.quality];
  return `${num(r.value, METRICS[metric].digits)} ${METRICS[metric].unit}${note ? ` (${note})` : ""}`;
};

function roomMap(twin, selected) {
  const height = 124;
  return html`<svg id="room-map" viewBox="0 0 640 ${60 + twin.zones.length * (height + 8)}" role="group" aria-label="Sơ đồ phòng">
    <rect x="170" y="6" width="300" height="26" rx="4" fill="none" stroke="currentColor" opacity=".5"/>
    <text x="320" y="24" text-anchor="middle">BẢNG / MÀN CHIẾU</text>
    ${twin.zones.map((z, i) => {
      const y = 46 + i * (height + 8);
      const light = z.actuators.find((a) => a.type === "light");
      const fan = z.actuators.find((a) => a.type === "fan");
      const co2 = z.reported.co2_ppm ? z.reported.co2_ppm.value : null;
      const seen = (m) => z.reported[m];
      const readings = [...["temp_c", "rh"].filter(seen).map((m) => show(z, m)),
        ...["lux", "light_pct"].filter(seen).map((m) => `Ánh sáng ${show(z, m)}`)];
      const simulated = z.nodes.some((n) => n.kind === "simulated");
      return html`<g class="zone ${z.id === selected ? "selected" : ""}" data-zone="${z.id}" tabindex="0" role="button" aria-label="${z.name}">
        <rect class="box" x="10" y="${y}" width="620" height="${height}" rx="10"/>
        <text x="26" y="${y + 26}">${z.id} · ${z.name}</text>
        <text x="26" y="${y + 46}" class="small">${z.online ? "● online" : "✕ offline"}${simulated ? " · MÔ PHỎNG" : ""}</text>
        <text x="26" y="${y + 74}">${OCCUPANCY[z.occupancy]}</text>
        <text x="26" y="${y + 98}">${readings.join(" · ") || "–"}</text>
        <text x="26" y="${y + 118}" class="small">${co2 === null ? "Không có cảm biến CO2" : `${co2Level(co2)[1]} · ${num(co2)} ppm`}</text>
        <circle cx="440" cy="${y + 56}" r="26" fill="#f2c200" opacity="${(light?.reported ?? 0) / 100}"/>
        <circle cx="440" cy="${y + 56}" r="26" fill="none" stroke="currentColor"/>
        <text x="440" y="${y + 104}" text-anchor="middle">Đèn ${light?.reported ?? "–"}%</text>
        ${fan ? html`<g class="fan ${fan.reported ? "spin" : ""}">
            <circle cx="560" cy="${y + 56}" r="26" fill="none" stroke="currentColor"/>
            <path d="M560 ${y + 56} l0 -22 a12 12 0 0 1 8 18 z M560 ${y + 56} l19 11 a12 12 0 0 1 -20 3 z M560 ${y + 56} l-19 11 a12 12 0 0 1 12 -21 z" fill="currentColor"/>
          </g>
          <text x="560" y="${y + 104}" text-anchor="middle">Quạt ${fan.reported === null ? "–" : fan.reported ? "BẬT" : "tắt"}</text>` : ""}
      </g>`;
    })}
  </svg>`;
}

function actuatorBlock(a, admin) {
  const value = a.reported === null ? "–" : a.type === "light" ? `${a.reported}%` : a.reported ? "BẬT" : "tắt";
  return html`<div class="card" data-actuator="${a.id}">
    <div class="row"><h3>${NAMES[a.type]}: ${value}</h3><span class="badge">${SYNC[a.sync]}</span></div>
    <p class="muted">${a.reason || "Chưa có quyết định"}${a.override_until ? ` · override đến ${time(a.override_until)}` : ""}</p>
    ${admin ? html`<div class="row">
      ${a.type === "light"
        ? [0, 20, 50, 100].map((v) => html`<button data-send="${v}">${v}%</button>`)
        : html`<button data-send="1">Bật</button><button data-send="0">Tắt</button>`}
      ${a.override_until ? html`<button data-auto>Trả về tự động</button>` : ""}
    </div>` : ""}
  </div>`;
}

function detail(zone, admin, minutes, feedback) {
  if (!zone) return html`<p class="muted">Chọn một khu vực.</p>`;
  const metrics = Object.keys(METRICS).filter((m) => zone.reported[m]);
  return html`<div class="stack">
    <div class="card"><h2>${zone.id} · ${zone.name}</h2>
      <table>${metrics.map((m) => html`<tr><th>${METRICS[m].label}</th><td>${show(zone, m)}</td></tr>`)}
        <tr><th>Hiện diện</th><td>${OCCUPANCY[zone.occupancy]}</td></tr>
        <tr><th>Node</th><td>${zone.nodes.map((n) => `${n.id} (${n.status})`).join(", ")}</td></tr></table>
      ${admin ? html`<label class="row">Thời hạn override
        <select id="minutes">${[5, 15, 30, 60, 120].map((m) => html`<option value="${m}" ${m === minutes ? "selected" : ""}>${m} phút</option>`)}</select></label>` : ""}
      <p role="status">${feedback}</p>
    </div>
    ${zone.actuators.map((a) => actuatorBlock(a, admin))}
  </div>`;
}

export default async function overview(root) {
  const admin = store.user.role === "admin";
  let selected = store.twin.zones[0]?.id;
  let minutes = 30;
  let feedback = "";
  let waiting = null;
  let alerts = (await api("/alerts?status=active&limit=8")).items;

  set(root, html`<div class="stack">
    <div class="card row" id="bar"></div>
    <div class="tiles" id="tiles"></div>
    <div class="split"><div class="card" id="map"></div><div id="detail"></div></div>
    <div class="card"><h2>Cảnh báo đang mở</h2><div id="alerts" class="scroll"></div></div>
  </div>`);

  function draw() {
    const twin = store.twin;
    const room = twin.room;
    if (!root.contains(document.activeElement) || document.activeElement.tagName !== "SELECT") {
      set($("#detail", root), detail(twin.zones.find((z) => z.id === selected), admin, minutes, feedback));
    }
    set($("#bar", root), html`<strong>${room.name}</strong>
      ${Object.entries(MODES).map(([key, label]) =>
        html`<button data-mode="${key}" class="${room.mode === key ? "on" : ""}" ${admin ? "" : "disabled"}>${label}</button>`)}
      <span class="muted">nguồn: ${room.mode_source === "auto" ? "tự động" : room.mode_source === "manual" ? "thủ công" : "mặc định"}</span>
      ${admin ? html`<button data-pause="${room.auto_paused_until ? 0 : 30}">${room.auto_paused_until
        ? `Bật lại tự động (đang tạm dừng đến ${time(room.auto_paused_until)})` : "Tạm dừng tự động 30 phút"}</button>` : ""}`);
    const [level, label] = co2Level(room.co2_ppm);
    const online = twin.zones.filter((z) => z.online).length;
    set($("#tiles", root), html`
      <div class="card tile">CO2 phòng ${room.co2_zone ? `(đo tại ${room.co2_zone})` : ""}<b>${num(room.co2_ppm)} ppm</b><span class="badge ${level}">${label}</span></div>
      <div class="card tile">Khu vực online<b>${online}/${twin.zones.length}</b></div>
      <div class="card tile">Cảnh báo nghiêm trọng<b>${twin.alert_counts.critical || 0}</b></div>
      <div class="card tile">Cảnh báo thường<b>${twin.alert_counts.warning || 0}</b></div>`);
    set($("#map", root), roomMap(twin, selected));
    set($("#alerts", root), alerts.length ? html`<table>${alerts.map((a) => html`<tr>
        <td><span class="badge ${a.severity}">${SEVERITY[a.severity]}</span></td><td>${a.message}</td>
        <td class="muted">${time(a.opened_at)}</td>
        <td>${admin && a.status === "open" ? html`<button data-ack="${a.id}">Xác nhận</button>` : a.status === "acknowledged" ? "đã xác nhận" : ""}</td>
      </tr>`)}</table>` : html`<p class="muted">Không có cảnh báo.</p>`);
  }

  root.addEventListener("click", async (event) => {
    const zone = event.target.closest("[data-zone]");
    if (zone) { selected = zone.dataset.zone; feedback = ""; return draw(); }
    const button = event.target.closest("button");
    if (!button) return;
    const d = button.dataset;
    button.blur();
    try {
      if (d.mode) store.twin = await api(`/rooms/${store.room}/mode`, { method: "PUT", body: { mode: d.mode } });
      else if (d.pause !== undefined) store.twin = await api(`/rooms/${store.room}/automation`, { method: "PUT", body: { minutes: Number(d.pause) } });
      else if (d.ack) await api(`/alerts/${d.ack}/ack`, { method: "POST" });
      else if (d.send !== undefined || d.auto !== undefined) {
        const id = button.closest("[data-actuator]").dataset.actuator;
        if (d.auto !== undefined) {
          await api(`/actuators/${id}/override`, { method: "DELETE" });
          feedback = "Đã trả thiết bị về tự động.";
        } else {
          feedback = "… Đang gửi lệnh";
          draw();
          const command = await api(`/actuators/${id}/commands`, { method: "POST", body: { value: Number(d.send), duration_min: minutes } });
          waiting = command.cmd_id;
          feedback = "… Đang chờ thiết bị xác nhận";
        }
      }
    } catch (error) {
      feedback = `✕ Thất bại: ${error.message}`;
    }
    draw();
  });
  root.addEventListener("change", (event) => {
    if (event.target.id === "minutes") { minutes = Number(event.target.value); event.target.blur(); }
  });
  root.addEventListener("keydown", (event) => {
    const zone = event.target.closest("[data-zone]");
    if (zone && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); selected = zone.dataset.zone; draw(); }
  });

  store.listeners.add(async (type, data) => {
    if (type === "command.update" && data.cmd_id === waiting && data.status !== "pending") {
      feedback = data.status === "ok" ? `✓ Thiết bị đã thực hiện (${data.latency_ms} ms)` : `✕ Lệnh ${CMD[data.status]}`;
      waiting = null;
    }
    if (type.startsWith("alert.")) alerts = (await api("/alerts?status=active&limit=8")).items;
    if (root.isConnected) draw();
  });
  draw();
  const timer = setInterval(async () => {
    store.twin = await api(`/rooms/${store.room}/twin`, { quiet: true }).catch(() => store.twin);
    if (root.isConnected && !$$("select:focus", root).length) draw();
  }, 15000);
  return () => clearInterval(timer);
}

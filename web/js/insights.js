import { api, store } from "./api.js";
import { lineChart, zoneColor } from "./charts.js";
import { $, set, html, num, time, toast } from "./util.js";

const minutes = (v) => (v === null || v === undefined ? "không vượt" : `sau ${num(v)} phút`);

export default async function insights(root) {
  const admin = store.user.role === "admin";
  let chart = null;

  set(root, html`<div class="stack">
    <div class="tiles" id="model"></div>
    <div class="card"><h2>Mô phỏng what-if CO2 (ước lượng từ mô hình, không phải số đo)</h2>
      <form id="whatif" class="row">
        <label>Số người <input type="number" name="people" value="40" min="0" max="300" required></label>
        <label>Số phút <input type="number" name="minutes" value="45" min="1" max="240" required></label>
        <label>Thông gió <select name="ach">
          <option value="0.5">Đóng kín (0,5 lần/giờ)</option><option value="2">Mở cửa (2 lần/giờ)</option>
          <option value="4">Có quạt thông gió (4 lần/giờ)</option></select></label>
        <button class="primary">Mô phỏng</button>
      </form>
      <p id="result" role="status"></p>
      <div class="chart"><canvas id="sim" aria-label="CO2 dự báo theo phút"></canvas></div>
    </div>
    <div class="card"><h2>Độ tin cậy (7 ngày gần nhất)</h2><div id="reliability" class="scroll"></div>
      ${admin ? html`<form id="intervention" class="row"><label>Ghi can thiệp thủ công
        <input name="note" minlength="3" maxlength="500" required></label><button>Ghi</button></form>` : ""}
    </div>
    <div class="card"><h2>Lãng phí năng lượng (7 ngày)</h2><div id="energy" class="scroll"></div></div>
  </div>`);

  async function load() {
    const [model, reliability, energy] = await Promise.all(
      [api(`/rooms/${store.room}/co2-model`), api("/metrics/reliability"), api("/energy/summary")]);
    const f = model.forecast;
    set($("#model", root), html`
      <div class="card tile">CO2 hiện tại<b>${num(model.co2_ppm)} ppm</b></div>
      <div class="card tile">Xu hướng 5 phút<b>${f ? `${num(f.slope_ppm_min, 1)} ppm/phút` : "chưa đủ mẫu"}</b>
        <span class="muted">${f ? `1000 ppm: ${minutes(f.minutes_to_1000)}` : ""}</span></div>
      <div class="card tile">Thông gió ước lượng<b>${model.ach_estimate === null ? "–" : num(model.ach_estimate, 2) + " lần/giờ"}</b>
        <span class="muted">cần một đoạn phòng trống có CO2 giảm</span></div>
      <div class="card tile">Số người ước lượng<b>${model.people_estimate ?? "–"}</b>
        <span class="muted">thể tích phòng ${num(model.volume_m3)} m³</span></div>`);
    set($("#reliability", root), html`<table>
      <tr><th>Node</th><th>Loại</th><th>Đến đích</th><th>Nhận / kỳ vọng</th><th>Gửi bù</th><th>Chạy liên tục dài nhất</th><th>Lần offline</th></tr>
      ${reliability.nodes.map((n) => html`<tr><td>${n.node}</td>
        <td><span class="badge ${n.kind === "simulated" ? "sim" : ""}">${n.kind === "simulated" ? "MÔ PHỎNG" : "thật"}</span></td>
        <td>${n.delivery_pct === null ? "–" : n.delivery_pct + "%"}</td><td>${n.received} / ${n.expected}</td><td>${n.buffered}</td>
        <td>${num(n.longest_run_s / 3600, 2)} giờ</td><td>${n.offline_events}</td></tr>`)}</table>
      <p class="muted">Can thiệp thủ công: ${reliability.interventions.length} · Bản tin bị từ chối: ${reliability.rejected_messages}</p>`);
    set($("#energy", root), html`<p>Tổng ${num(energy.total_wh, 1)} Wh ≈ ${num(energy.cost_vnd)} đ. <span class="muted">${energy.note}</span></p>
      <table><tr><th>Khu</th><th>Bắt đầu</th><th>Kết thúc</th><th>Wh</th></tr>
      ${energy.events.map((e) => html`<tr><td>${e.zone_id} (${e.actuator_id})</td><td>${time(e.started_at)}</td>
        <td>${e.ended_at ? time(e.ended_at) : "đang diễn ra"}</td><td>${num(e.energy_wh, 2)}</td></tr>`)}</table>`);
  }

  async function simulate() {
    const body = Object.fromEntries([...new FormData($("#whatif", root))].map(([k, v]) => [k, Number(v)]));
    const result = await api(`/rooms/${store.room}/co2-model/what-if`, { method: "POST", body });
    $("#result", root).textContent =
      `Bắt đầu ${num(result.co2_start)} ppm. Vượt 1000 ppm: ${minutes(result.minutes_to_1000)}. Vượt 1500 ppm: ${minutes(result.minutes_to_1500)}.`;
    chart?.destroy();
    const last = result.series.at(-1)[0];
    chart = lineChart($("#sim", root), [
      { label: "CO2 dự báo", borderColor: zoneColor(0), data: result.series.map(([x, y]) => ({ x, y })) },
      { label: "Ngưỡng 1000 ppm", borderColor: "#dc3c3d", borderDash: [6, 4], data: [{ x: 0, y: 1000 }, { x: last, y: 1000 }] },
    ], { unit: "ppm", formatX: (v) => `${v}'`, titleX: (v) => `Phút ${v}` });
  }

  root.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (event.target.id === "whatif") return simulate();
    const form = event.target;
    await api("/metrics/interventions", { method: "POST", body: { note: form.note.value } });
    form.reset();
    toast("Đã ghi can thiệp.");
    load();
  });
  await load();
  await simulate();
  const timer = setInterval(load, 30000);
  return () => { clearInterval(timer); chart?.destroy(); };
}

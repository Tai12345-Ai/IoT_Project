import { api, store } from "./api.js";
import { $, $$, set, html, toast, METRICS, MODES } from "./util.js";

const LIMITS = [["crit_lo", "Nguy cấp dưới"], ["warn_lo", "Cảnh báo dưới"], ["warn_hi", "Cảnh báo trên"], ["crit_hi", "Nguy cấp trên"]];
const POLICY = [["light_pct", "Đèn %"], ["bright_light_pct", "Đèn % khi trời sáng"], ["fan_on_c", "Quạt bật từ °C"], ["fan_on_co2", "Quạt bật từ ppm CO2"]];
const input = (name, value) => html`<input type="number" step="any" name="${name}" value="${value ?? ""}">`;
const value = (row, name) => {
  const text = $(`[name="${name}"]`, row).value.trim();
  return text === "" ? null : Number(text);
};

export default async function config(root) {
  let zoneId = store.twin.zones[0]?.id;
  let mode = "lecture";

  async function load() {
    const [zones, thresholds, policies] = await Promise.all(
      [api("/zones"), api(`/zones/${zoneId}/thresholds`), api("/policies")]);
    const zone = zones.items.find((z) => z.id === zoneId);
    set(root, html`<div class="stack">
      <div class="card"><div class="row"><h2>Ngưỡng cảnh báo</h2>
        <select id="zone">${zones.items.map((z) => html`<option value="${z.id}" ${z.id === zoneId ? "selected" : ""}>${z.id} · ${z.name}</option>`)}</select></div>
        <table><tr><th>Đại lượng</th>${LIMITS.map((l) => html`<th>${l[1]}</th>`)}<th>Độ trễ</th><th>Số mẫu xác nhận</th></tr>
        ${thresholds.items.map((t) => html`<tr data-metric="${t.metric}" data-confirm-s="${t.confirm_s}">
          <td>${METRICS[t.metric].label} (${METRICS[t.metric].unit})</td>${LIMITS.map((l) => html`<td>${input(l[0], t[l[0]])}</td>`)}
          <td>${input("hysteresis", t.hysteresis)}</td><td>${input("confirm_samples", t.confirm_samples)}</td></tr>`)}</table>
        <button class="primary" data-save="thresholds">Lưu ngưỡng</button></div>
      <div class="card"><div class="row"><h2>Chính sách chế độ</h2>
        <select id="mode">${["lecture", "presentation", "group"].map((m) => html`<option value="${m}" ${m === mode ? "selected" : ""}>${MODES[m]}</option>`)}</select></div>
        <table><tr><th>Vai trò khu</th>${POLICY.map((p) => html`<th>${p[1]}</th>`)}</tr>
        ${policies.items.filter((p) => p.mode === mode).map((p) => html`<tr data-role="${p.zone_role}">
          <td>${p.zone_role}</td>${POLICY.map((f) => html`<td>${input(f[0], p[f[0]])}</td>`)}</tr>`)}</table>
        <button class="primary" data-save="policy">Lưu chính sách</button></div>
      <div class="grid2">
        <form class="card stack" id="calibration"><h2>Hiệu chuẩn ánh sáng khu ${zoneId}</h2>
          <p class="muted">Phần ánh sáng cảm biến nhận từ đèn của chính khu khi đèn 100%.</p>
          <label>lux ${input("light_gain_lux", zone.light_gain_lux)}</label>
          <label>% tương đối ${input("light_gain_pct", zone.light_gain_pct)}</label>
          <button>Lưu hiệu chuẩn</button></form>
        <form class="card stack" id="room"><h2>Thông số phòng (mô hình CO2)</h2>
          <label>Thể tích m³ <input type="number" step="any" name="volume_m3" value="150" required></label>
          <label>CO2 ngoài trời ppm <input type="number" step="any" name="outdoor_co2_ppm" value="420" required></label>
          <button>Lưu thông số phòng</button></form>
      </div>
      <form class="card row" id="node"><h2>Thêm node</h2>
        <label>Mã node <input name="id" pattern="[a-z0-9\\-]{3,30}" required placeholder="node-z4"></label>
        <label>Mã khu <input name="zone_id" required placeholder="Z4"></label>
        <label>Tên khu <input name="zone_name"></label>
        <label><input type="checkbox" name="has_fan"> có quạt</label>
        <button>Thêm</button></form>
    </div>`);
    const model = await api(`/rooms/${store.room}/co2-model`);
    $('[name="volume_m3"]', root).value = model.volume_m3;
    $('[name="outdoor_co2_ppm"]', root).value = model.outdoor_co2_ppm;
  }

  async function save(kind) {
    if (kind === "thresholds") {
      const body = $$("tr[data-metric]", root).map((row) => ({
        metric: row.dataset.metric, confirm_s: Number(row.dataset.confirmS),
        ...Object.fromEntries(LIMITS.map((l) => [l[0], value(row, l[0])])),
        hysteresis: value(row, "hysteresis") ?? 0, confirm_samples: value(row, "confirm_samples") ?? 3,
      }));
      await api(`/zones/${zoneId}/thresholds`, { method: "PUT", body });
    } else {
      const body = $$("tr[data-role]", root).map((row) => ({
        zone_role: row.dataset.role, ...Object.fromEntries(POLICY.map((f) => [f[0], value(row, f[0])])),
      }));
      await api(`/policies/${mode}`, { method: "PUT", body });
    }
    toast("Đã lưu.");
  }

  root.addEventListener("change", (event) => {
    if (event.target.id === "zone") { zoneId = event.target.value; load(); }
    if (event.target.id === "mode") { mode = event.target.value; load(); }
  });
  root.addEventListener("click", (event) => {
    if (event.target.dataset.save) save(event.target.dataset.save).catch(() => {});
  });
  root.addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.target;
    const data = Object.fromEntries(new FormData(form));
    if (form.id === "calibration") {
      await api(`/zones/${zoneId}/calibration`, { method: "PUT", body: { light_gain_lux: Number(data.light_gain_lux), light_gain_pct: Number(data.light_gain_pct) } });
      toast("Đã lưu hiệu chuẩn.");
    } else if (form.id === "room") {
      await api(`/rooms/${store.room}`, { method: "PUT", body: { volume_m3: Number(data.volume_m3), outdoor_co2_ppm: Number(data.outdoor_co2_ppm) } });
      toast("Đã lưu thông số phòng.");
    } else {
      const result = await api("/nodes", { method: "POST", body: { ...data, zone_name: data.zone_name || null, has_fan: "has_fan" in data } });
      toast(result.next_step);
      load();
    }
  });
  await load();
}

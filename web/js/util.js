const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

class Safe {
  constructor(s) { this.s = s; }
  toString() { return this.s; }
}

const render = (v) => {
  if (v instanceof Safe) return v.s;
  if (Array.isArray(v)) return v.map(render).join("");
  if (v === null || v === undefined || v === false) return "";
  return String(v).replace(/[&<>"']/g, (c) => ESC[c]);
};

/** Template HTML tự escape mọi giá trị chèn vào. */
export const html = (strings, ...values) =>
  new Safe(strings.reduce((out, s, i) => out + s + (i < values.length ? render(values[i]) : ""), ""));

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export const set = (el, content) => { el.innerHTML = render(content); };

const TZ = { timeZone: "Asia/Ho_Chi_Minh" };
export const time = (ms) => (ms ? new Date(ms).toLocaleString("vi-VN", TZ) : "–");
export const clockTime = (ms) =>
  new Date(ms).toLocaleTimeString("vi-VN", { ...TZ, hour: "2-digit", minute: "2-digit" });
export const num = (v, digits = 0) => (v === null || v === undefined ? "–" : Number(v).toFixed(digits));

export const MODES = { lecture: "Lecture", presentation: "Presentation", group: "Group Work", empty: "Empty" };
export const METRICS = {
  temp_c: { label: "Nhiệt độ", unit: "°C", digits: 1 },
  rh: { label: "Độ ẩm", unit: "%", digits: 0 },
  co2_ppm: { label: "CO2", unit: "ppm", digits: 0 },
  lux: { label: "Ánh sáng", unit: "lux", digits: 0 },
  light_pct: { label: "Ánh sáng tương đối", unit: "%", digits: 0 },
};
export const QUALITY = { good: "", suspect: "nghi ngờ", bad: "lỗi", stale: "dữ liệu cũ", missing: "mất tín hiệu" };
export const SEVERITY = { info: "ℹ Thông tin", warning: "▲ Cảnh báo", critical: "■ Nghiêm trọng" };
export const SYNC = {
  in_sync: "✓ đã đồng bộ", pending: "… đang chờ ACK", offline: "✕ offline",
  failed: "✕ lệnh thất bại", out_of_sync: "▲ chưa đồng bộ",
};
export const CMD = {
  pending: "đang chờ", ok: "thành công", rejected: "bị từ chối", expired: "hết hạn",
  timeout: "không phản hồi", superseded: "bị thay thế",
};

export const co2Level = (ppm) => {
  if (ppm === null || ppm === undefined) return ["", "chưa có CO2"];
  if (ppm > 1500) return ["critical", "■ CO2 rất cao"];
  if (ppm > 1000) return ["warning", "▲ CO2 cao"];
  return ["good", "● CO2 tốt"];
};

export function toast(message, isError = false) {
  const el = document.createElement("div");
  el.textContent = message;
  if (isError) el.className = "error";
  $("#toast").append(el);
  setTimeout(() => el.remove(), 5000);
}

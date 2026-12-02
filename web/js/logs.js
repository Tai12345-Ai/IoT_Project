import { api, store } from "./api.js";
import { $, set, html, num, time, SEVERITY, CMD } from "./util.js";

const STATUS = { open: "đang mở", acknowledged: "đã xác nhận", closed: "đã đóng" };

export default async function logs(root) {
  const admin = store.user.role === "admin";
  let filter = "active";

  set(root, html`<div class="stack">
    <div class="card"><div class="row"><h2>Cảnh báo</h2>
      <select id="filter"><option value="active">Chưa đóng</option><option value="">Tất cả</option></select></div>
      <div id="alerts" class="scroll"></div></div>
    ${admin ? html`<div class="card"><h2>Lịch sử lệnh</h2><div id="commands" class="scroll"></div></div>
    <div class="grid2"><div class="card"><h2>Nhật ký thao tác</h2><div id="audit" class="scroll"></div></div>
    <div class="card"><h2>Bản tin bị từ chối</h2><div id="rejects" class="scroll"></div></div></div>` : ""}
  </div>`);

  async function load() {
    const alerts = (await api(`/alerts?limit=100${filter ? "&status=" + filter : ""}`)).items;
    set($("#alerts", root), html`<table><tr><th>Mức</th><th>Nội dung</th><th>Mở lúc</th><th>Trạng thái</th><th></th></tr>
      ${alerts.map((a) => html`<tr><td><span class="badge ${a.severity}">${SEVERITY[a.severity]}</span></td>
        <td>${a.message}</td><td>${time(a.opened_at)}</td>
        <td>${STATUS[a.status]}${a.closed_at ? ` · ${time(a.closed_at)}` : ""}</td>
        <td>${admin && a.status === "open" ? html`<button data-ack="${a.id}">Xác nhận</button>` : ""}
            ${admin && a.status !== "closed" ? html`<button data-close="${a.id}">Đóng</button>` : ""}</td></tr>`)}</table>`);
    if (!admin) return;
    const [commands, audit, rejects] = await Promise.all(
      [api("/commands?limit=100"), api("/audit?limit=100"), api("/ingest/rejects?limit=100")]);
    set($("#commands", root), html`<table><tr><th>Thời gian</th><th>Thiết bị</th><th>Giá trị</th><th>Nguồn</th><th>Kết quả</th><th>Trễ ACK</th></tr>
      ${commands.items.map((c) => html`<tr><td>${time(c.created_at)}</td><td>${c.actuator_id}</td><td>${c.value}</td>
        <td>${c.requested_by || c.source}</td><td>${CMD[c.status]}</td><td>${c.latency_ms === null ? "–" : num(c.latency_ms) + " ms"}</td></tr>`)}</table>`);
    set($("#audit", root), html`<table>${audit.items.map((a) => html`<tr><td>${time(a.ts)}</td><td>${a.actor}</td>
      <td>${a.action} ${a.target || ""}</td></tr>`)}</table>`);
    set($("#rejects", root), rejects.items.length
      ? html`<table>${rejects.items.map((r) => html`<tr><td>${time(r.ts)}</td><td>${r.reason}<br><span class="muted">${r.topic}</span></td></tr>`)}</table>`
      : html`<p class="muted">Chưa có.</p>`);
  }

  root.addEventListener("change", (event) => {
    if (event.target.id === "filter") { filter = event.target.value; load(); }
  });
  root.addEventListener("click", async (event) => {
    const { ack, close } = event.target.dataset;
    if (!ack && !close) return;
    await api(`/alerts/${ack || close}/${ack ? "ack" : "close"}`, { method: "POST" });
    load();
  });
  await load();
  const timer = setInterval(load, 10000);
  return () => clearInterval(timer);
}

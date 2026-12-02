import { api, store } from "./api.js";
import { lineChart, zoneColor } from "./charts.js";
import { $, $$, set, html, num, time, METRICS } from "./util.js";

const RANGES = [["1h", 1, 30], ["6h", 6, 120], ["24h", 24, 600], ["7 ngày", 168, 3600]];
const SHOWN = ["co2_ppm", "temp_c", "rh", "lux"];

export default async function history(root) {
  const zones = store.twin.zones;
  let range = 0;
  let charts = [];

  set(root, html`<div class="stack">
    <div class="card row">Khoảng thời gian (giờ Việt Nam)
      ${RANGES.map((r, i) => html`<button data-range="${i}">${r[0]}</button>`)}
      <button id="refresh">Tải lại</button></div>
    <div class="grid2">${SHOWN.map((m) => html`<div class="card"><h2>${METRICS[m].label} (${METRICS[m].unit})</h2>
      <div class="chart"><canvas id="c-${m}" aria-label="${METRICS[m].label} theo thời gian"></canvas></div></div>`)}</div>
    <details class="card"><summary>Xem dạng bảng</summary><div class="scroll" id="table"></div></details>
  </div>`);

  async function load() {
    $$("[data-range]", root).forEach((b) => b.classList.toggle("on", Number(b.dataset.range) === range));
    const [, hours, interval] = RANGES[range];
    const to = Date.now();
    const from = to - hours * 3600000;
    const series = await Promise.all(zones.map((z) =>
      api(`/zones/${z.id}/telemetry/aggregate?from=${from}&to=${to}&interval=${interval}`)));
    if (!root.isConnected) return;
    charts.forEach((c) => c.destroy());
    charts = SHOWN.map((metric) => {
      const datasets = zones.map((z, i) => {
        const points = [];
        let previous = null;
        for (const row of series[i].items) {
          if (row[metric] === null) continue;
          if (previous !== null && row.ts - previous > interval * 2500) points.push({ x: previous + 1, y: null });
          points.push({ x: row.ts, y: row[metric] });
          previous = row.ts;
        }
        return { label: z.id, borderColor: zoneColor(i), data: points };
      }).filter((d) => d.data.length);
      return lineChart($(`#c-${metric}`, root), datasets, { unit: METRICS[metric].unit });
    });
    const rows = zones.flatMap((z, i) => series[i].items.map((r) => ({ zone: z.id, ...r })))
      .sort((a, b) => b.ts - a.ts).slice(0, 200);
    set($("#table", root), html`<table><tr><th>Thời gian</th><th>Khu</th>${SHOWN.map((m) => html`<th>${METRICS[m].label}</th>`)}</tr>
      ${rows.map((r) => html`<tr><td>${time(r.ts)}</td><td>${r.zone}</td>${SHOWN.map((m) => html`<td>${num(r[m], METRICS[m].digits)}</td>`)}</tr>`)}</table>`);
  }

  root.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.range !== undefined) range = Number(button.dataset.range);
    load();
  });
  await load();
  const timer = setInterval(load, 30000);
  return () => { clearInterval(timer); charts.forEach((c) => c.destroy()); };
}

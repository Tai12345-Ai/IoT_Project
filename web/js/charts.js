/** Biểu đồ đường: một trục, màu gắn với khu vực, tooltip theo mốc thời gian. */
import { clockTime, time } from "./util.js";

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const zoneColor = (index) => css(`--z${(index % 4) + 1}`);

export function lineChart(canvas, datasets, { formatX = clockTime, titleX = time, unit = "" } = {}) {
  const grid = css("--line");
  const ink = css("--muted");
  return new Chart(canvas, {
    type: "line",
    data: {
      datasets: datasets.map((d) => ({
        borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0, spanGaps: false,
        ...d, backgroundColor: d.borderColor,
      })),
    },
    options: {
      animation: false, responsive: true, maintainAspectRatio: false, parsing: false, normalized: true,
      interaction: { mode: "nearest", axis: "x", intersect: false },
      scales: {
        x: { type: "linear", bounds: "data", grid: { display: false }, ticks: { color: ink, maxTicksLimit: 7, callback: (v) => formatX(v) } },
        y: { grid: { color: grid }, ticks: { color: ink } },
      },
      plugins: {
        legend: { display: datasets.length > 1, labels: { color: ink, boxWidth: 12, boxHeight: 2 } },
        tooltip: {
          callbacks: {
            title: (items) => titleX(items[0].parsed.x),
            label: (item) => `${item.dataset.label}: ${item.parsed.y} ${unit}`,
          },
        },
      },
    },
  });
}

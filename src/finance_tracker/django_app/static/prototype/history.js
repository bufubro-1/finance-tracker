/* Wealth history line. All texts come from the server; the integers only place the marks (BR-011, FR-015). */
(() => {
  "use strict";
  const wrap = document.querySelector("[data-history]");
  const canvas = document.getElementById("history-chart");
  const source = document.getElementById("history-data");
  if (!wrap || !canvas || !source || typeof window.Chart !== "function") return;
  const points = JSON.parse(source.textContent).points;
  const root = document.documentElement;
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Read from the wrapper: the band of the main screen is dark in both themes.
  const token = (name) => window.getComputedStyle(wrap).getPropertyValue(name).trim();
  // Day numbers count from 1970-01-01 in UTC, so the time zone of the browser cannot move a date.
  const dateText = (day) => (Number.isInteger(day) ? new Date(day * 86400000).toISOString().slice(0, 10) : "");
  // The hollow fill is the surface colour: the line and the grid must not shine through.
  const fills = () => points.map((point) => token(point.incomplete ? "--ft-surface" : "--c1"));
  const broken = (context) => points[context.p0DataIndex].incomplete || points[context.p1DataIndex].incomplete;

  wrap.classList.add("ready"); // reveal the canvas first so Chart.js measures a real box
  let chart;
  try {
    chart = new window.Chart(canvas, {
      type: "line",
      data: {
        datasets: [{
          // An unknown subtotal stays in the data as null: it gets no mark and cuts the line.
          data: points.map((point) => ({ x: point.day, y: point.minor })),
          borderColor: token("--c1"), borderWidth: 2, spanGaps: false, tension: 0,
          pointBackgroundColor: fills(), pointBorderColor: token("--c1"), pointBorderWidth: 2,
          pointRadius: points.map((point) => (point.incomplete || points.length <= 31 ? 4 : 2)),
          pointHoverRadius: 6, pointHitRadius: 12,
          // Cut on both sides of an incomplete point, so a missing value never looks like a loss.
          segment: { borderColor: (context) => (broken(context) ? "transparent" : undefined) },
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false, parsing: false,
        animation: reduced ? false : { duration: 500 },
        interaction: { mode: "nearest", axis: "x", intersect: false },
        scales: {
          x: {
            type: "linear", bounds: "data", grid: { display: false }, border: { color: token("--ft-border") },
            ticks: { color: token("--ft-muted"), precision: 0, maxTicksLimit: 5, maxRotation: 0, callback: dateText },
          },
          y: {
            grid: { color: token("--ft-border") }, border: { display: false },
            ticks: { color: token("--ft-muted"), maxTicksLimit: 5, callback: (value) => (value / 100).toLocaleString("en-US", { maximumFractionDigits: 2 }) },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            displayColors: false,
            callbacks: {
              title: (items) => (items.length ? points[items[0].dataIndex].date : ""),
              label: (item) => points[item.dataIndex].text,
              afterLabel: (item) => points[item.dataIndex].note,
            },
          },
        },
      },
    });
  } catch (_) {
    wrap.classList.remove("ready"); // the summary and the table stay; no empty box
    return;
  }

  // theme.js changes data-bs-theme only; recolour without touching it.
  new MutationObserver(() => {
    const dataset = chart.data.datasets[0], { x, y } = chart.options.scales;
    dataset.borderColor = dataset.pointBorderColor = token("--c1");
    dataset.pointBackgroundColor = fills();
    x.ticks.color = y.ticks.color = token("--ft-muted");
    x.border.color = y.grid.color = token("--ft-border");
    chart.update("none");
  }).observe(root, { attributes: true, attributeFilter: ["data-bs-theme"] });
})();

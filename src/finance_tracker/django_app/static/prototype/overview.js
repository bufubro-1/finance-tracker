/* Overview donut. Amount text comes from the server; the integers only size the arcs (BR-011, FR-014). */
(() => {
  "use strict";
  const wrap = document.querySelector("[data-overview]");
  const canvas = document.getElementById("overview-chart");
  const source = document.getElementById("overview-data");
  if (!wrap || !canvas || !source || typeof window.Chart !== "function") return;
  const data = JSON.parse(source.textContent);
  const root = document.documentElement;
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const token = (name) => window.getComputedStyle(root).getPropertyValue(name).trim();
  // DEC-054: one fixed colour per asset type; a unit without one is grey.
  const palette = () => data.slices.map((item) => token(`--asset-${String(item.unit).toLowerCase()}`) || token("--cgrey"));

  // Dashed outer arc: a symbolic marker for accounts without a known value, never a share.
  const unknownArc = {
    id: "unknownArc",
    afterDraw(chart) {
      const { chartArea, ctx } = chart;
      const radius = Math.min(chartArea.right - chartArea.left, chartArea.bottom - chartArea.top) / 2 + 9;
      const x = (chartArea.left + chartArea.right) / 2, y = (chartArea.top + chartArea.bottom) / 2;
      ctx.save();
      ctx.strokeStyle = token("--cgrey");
      ctx.lineWidth = 5;
      ctx.setLineDash([3, 5]);
      ctx.beginPath();
      ctx.arc(x, y, radius, -Math.PI / 2 - 0.55, -Math.PI / 2 - 0.1);
      ctx.stroke();
      ctx.restore();
    },
  };

  wrap.classList.add("ready"); // reveal the canvas first so Chart.js measures a real box
  // All known balances are 0.00: nothing to size, so draw a neutral decorative ring (not dataset data).
  const allZero = data.slices.length > 0 && data.slices.every((item) => item.minor === 0);
  const zeroRing = {
    id: "zeroRing",
    afterDraw(chart) {
      const { chartArea, ctx } = chart;
      const outer = Math.min(chartArea.right - chartArea.left, chartArea.bottom - chartArea.top) / 2, cutout = 0.76;
      ctx.save();
      ctx.strokeStyle = token("--ft-border");
      ctx.lineWidth = outer * (1 - cutout);
      ctx.beginPath();
      ctx.arc((chartArea.left + chartArea.right) / 2, (chartArea.top + chartArea.bottom) / 2, outer * (1 + cutout) / 2, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    },
  };

  let chart;
  try {
    chart = new window.Chart(canvas, {
      type: "doughnut",
      data: {
        labels: data.slices.map((item) => item.name),
        datasets: [{
          data: data.slices.map((item) => item.minor),
          backgroundColor: palette(), borderColor: token("--ft-surface"), borderWidth: 3, hoverOffset: 6,
        }],
      },
      plugins: [...(allZero ? [zeroRing] : []), ...(data.unknown > 0 ? [unknownArc] : [])],
      options: {
        layout: { padding: 16 }, responsive: true, maintainAspectRatio: false, cutout: "76%",
        animation: reduced ? false : { duration: 500 },
        plugins: {
          legend: { display: false },
          tooltip: { callbacks: { label: (item) => ` ${data.slices[item.dataIndex].name}: ${data.slices[item.dataIndex].text}` } },
        },
      },
    });
  } catch (_) {
    wrap.classList.remove("ready"); // keep the centre text and the table; no empty box
    return;
  }

  // theme.js changes data-bs-theme only; recolour without touching it.
  new MutationObserver(() => {
    const dataset = chart.data.datasets[0];
    dataset.backgroundColor = palette();
    dataset.borderColor = token("--ft-surface");
    chart.update("none");
  }).observe(root, { attributes: true, attributeFilter: ["data-bs-theme"] });
})();

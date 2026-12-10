"""TASK-040: run the real overview.js under node with a stub Chart (test tool only; skipped without node)."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

APP = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app"
DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const [file, payload, withChart, motion] = process.argv.slice(2);
const charts = []; let observer = null; const classes = new Set(); const removed = [];
class Chart {
  constructor(canvas, config) { if (withChart === "throws") throw new Error("boom"); this.config = config; this.data = config.data; this.updates = []; charts.push(this); }
  update(mode) { this.updates.push(mode); }
}
const root = { theme: "dark" };
const colours = { dark: { "--c1": "#d1", "--c2": "#d2", "--c3": "#d3", "--c4": "#d4", "--c5": "#d5", "--c6": "#d6", "--cgrey": "#dg", "--ft-surface": "#ds", "--ft-border": "#db" },
                  light: { "--c1": "#l1", "--c2": "#l2", "--c3": "#l3", "--c4": "#l4", "--c5": "#l5", "--c6": "#l6", "--cgrey": "#lg", "--ft-surface": "#ls", "--ft-border": "#lb" } };
const document = {
  documentElement: root,
  querySelector: () => ({ classList: { add: (c) => classes.add(c), remove: (c) => { classes.delete(c); removed.push(c); } } }),
  getElementById: (id) => (id === "overview-chart" ? {} : id === "overview-data" ? { textContent: payload } : null),
};
const window = {
  getComputedStyle: () => ({ getPropertyValue: (name) => " " + colours[root.theme][name] + " " }),
  matchMedia: () => ({ matches: motion !== "full" }),
};
if (withChart !== "no") window.Chart = Chart;
class MutationObserver { constructor(fn) { observer = fn; } observe(target, options) { this.options = options; observer.options = options; } }
vm.runInNewContext(fs.readFileSync(file, "utf8"), { document, window, MutationObserver, JSON, Math });
const out = { created: charts.length, ready: classes.has("ready"), removed };
if (charts.length) {
  const chart = charts[0], config = chart.config;
  out.type = config.type; out.data = chart.data.datasets[0].data; out.labels = chart.data.labels;
  out.plugins = config.plugins.map((p) => p.id);
  const byId = (id) => config.plugins.find((p) => p.id === id);
  const area = { left: 10, right: 310, top: 20, bottom: 320 };
  if (byId("zeroRing")) {
    const calls = [], ctx = { save() {}, restore() {}, beginPath() {}, stroke() { calls.push(["stroke"]); }, arc(...a) { calls.push(["arc", a]); } };
    byId("zeroRing").afterDraw({ ctx, chartArea: area });
    out.ring = { calls, strokeStyle: ctx.strokeStyle, lineWidth: ctx.lineWidth };
  }
  if (byId("unknownArc")) {
    const calls = [], ctx = { save() { calls.push(["save"]); }, restore() { calls.push(["restore"]); }, beginPath() {}, stroke() { calls.push(["stroke"]); },
      setLineDash(d) { calls.push(["dash", d]); }, arc(...a) { calls.push(["arc", a]); } };
    byId("unknownArc").afterDraw({ ctx, chartArea: area });
    out.arc = { calls, strokeStyle: ctx.strokeStyle };
  } out.animation = config.options.animation; out.cutout = config.options.cutout;
  out.colours = chart.data.datasets[0].backgroundColor.slice(); out.border = chart.data.datasets[0].borderColor;
  out.observed = observer.options.attributeFilter;
  const text = config.options.plugins.tooltip.callbacks.label;
  out.tooltip = chart.data.labels.map((_, i) => text({ dataIndex: i }));
  root.theme = "light"; observer();
  out.after = { colours: chart.data.datasets[0].backgroundColor.slice(), border: chart.data.datasets[0].borderColor, updates: chart.updates };
}
console.log(JSON.stringify(out));
"""

SLICES = [{"name": "A", "minor": 100, "text": "USD 1.00"}, {"name": "B <b>", "minor": 9223372036854775807, "text": "USD 92,233,720,368,547,758.07"}]


@pytest.fixture(autouse=True)
def _need_node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed (test tool only; the Python test image does not ship it)")


def run(tmp_path, payload, chart=True, motion="reduced"):
    driver = tmp_path / "driver.js"
    driver.write_text(DRIVER)
    out = subprocess.run(["node", str(driver), str(APP / "static/prototype/overview.js"), json.dumps(payload), chart if isinstance(chart, str) else ("yes" if chart else "no"), motion],
                         capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_dataset_is_the_payload_and_text_comes_from_the_server(tmp_path):
    result = run(tmp_path, {"slices": SLICES, "unknown": 0})
    assert result["type"] == "doughnut" and result["ready"] is True and result["cutout"] == "76%"
    assert result["data"][0] == 100 and len(result["data"]) == 2  # 2^63-1 may round in a JS number: arc size only
    assert result["labels"] == ["A", "B <b>"]
    assert result["tooltip"] == [" A: USD 1.00", " B <b>: USD 92,233,720,368,547,758.07"]
    assert result["colours"] == ["#d1", "#d2"] and result["border"] == "#ds"
    assert result["animation"] is False  # prefers-reduced-motion stub


def test_dashed_arc_only_when_accounts_are_unknown_even_without_slices(tmp_path):
    assert run(tmp_path, {"slices": SLICES, "unknown": 0})["plugins"] == []
    assert run(tmp_path, {"slices": SLICES, "unknown": 2})["plugins"] == ["unknownArc"]
    only_unknown = run(tmp_path, {"slices": [], "unknown": 1})
    assert only_unknown["plugins"] == ["unknownArc"] and only_unknown["data"] == []


def test_theme_change_recolours_without_recreating_the_chart(tmp_path):
    result = run(tmp_path, {"slices": SLICES, "unknown": 0})
    assert result["observed"] == ["data-bs-theme"] and result["created"] == 1
    assert result["after"]["colours"] == ["#l1", "#l2"] and result["after"]["border"] == "#ls"
    assert result["after"]["updates"] == ["none"]


def test_missing_chart_library_is_harmless(tmp_path):
    result = run(tmp_path, {"slices": SLICES, "unknown": 0}, chart=False)
    assert result == {"created": 0, "ready": False, "removed": []}


def test_dashed_arc_is_drawn_dashed_grey_and_outside_the_ring(tmp_path):
    result = run(tmp_path, {"slices": [], "unknown": 1})
    calls = result["arc"]["calls"]
    assert result["arc"]["strokeStyle"] == "#dg"  # --cgrey, dark stub
    assert ["dash", [3, 5]] in calls and ["stroke"] in calls and calls[0] == ["save"] and calls[-1] == ["restore"]
    (x, y, radius, start, end), = [c[1] for c in calls if c[0] == "arc"]
    assert (x, y) == (160, 170) and radius == 159 and start < end  # 150 (half the chart area) + 9


def test_animation_runs_unless_reduced_motion_is_requested(tmp_path):
    assert run(tmp_path, {"slices": SLICES, "unknown": 0}, motion="full")["animation"] == {"duration": 500}


def test_neutral_ring_only_when_known_balances_are_all_zero(tmp_path):
    zero = [{"name": "A", "minor": 0, "text": "USD 0.00"}, {"name": "B", "minor": 0, "text": "USD 0.00"}]
    result = run(tmp_path, {"slices": zero, "unknown": 0})
    assert result["plugins"] == ["zeroRing"] and result["data"] == [0, 0]  # the dataset still equals the payload
    assert result["ring"]["strokeStyle"] == "#db" and result["ring"]["calls"][-1] == ["stroke"]
    (x, y, radius, start, end), = [c[1] for c in result["ring"]["calls"] if c[0] == "arc"]
    assert (x, y) == (160, 170) and radius == 132.0 and end > start and result["ring"]["lineWidth"] == 36.0
    assert run(tmp_path, {"slices": [], "unknown": 1})["plugins"] == ["unknownArc"]  # all unknown: no ring
    assert run(tmp_path, {"slices": SLICES, "unknown": 0})["plugins"] == []
    assert run(tmp_path, {"slices": zero[:1] + SLICES[:1], "unknown": 0})["plugins"] == []


def test_colours_cycle_after_six_slices(tmp_path):
    seven = [{"name": str(i), "minor": 1, "text": "USD 0.01"} for i in range(7)]
    colours = run(tmp_path, {"slices": seven, "unknown": 0})["colours"]
    assert colours[:6] == ["#d1", "#d2", "#d3", "#d4", "#d5", "#d6"] and colours[6] == colours[0]


def test_a_throwing_chart_constructor_leaves_no_empty_box(tmp_path):
    result = run(tmp_path, {"slices": SLICES, "unknown": 0}, chart="throws")
    assert result["created"] == 0 and result["ready"] is False and result["removed"] == ["ready"]

"""TASK-010 part b: run the real history.js under node with a stub Chart (test tool only; skipped without node)."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

APP = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app"
DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const [file, payload, withChart, motion] = process.argv.slice(2);
const charts = [], classes = new Set(), removed = []; let observer = null, readyFirst = null;
class Chart {
  constructor(canvas, config) {
    if (withChart === "throws") throw new Error("boom");
    readyFirst = classes.has("ready"); this.config = config; this.data = config.data; this.options = config.options; this.updates = []; charts.push(this);
  }
  update(mode) { this.updates.push(mode); }
}
const root = { theme: "dark" };
const colours = { dark: { "--c1": "#d1", "--ft-surface": "#ds", "--ft-border": "#db", "--ft-muted": "#dm" },
                  light: { "--c1": "#l1", "--ft-surface": "#ls", "--ft-border": "#lb", "--ft-muted": "#lm" } };
const document = {
  documentElement: root,
  querySelector: () => ({ classList: { add: (c) => classes.add(c), remove: (c) => { classes.delete(c); removed.push(c); } } }),
  getElementById: (id) => (id === "history-chart" ? {} : id === "history-data" ? { textContent: payload } : null),
};
const window = {
  // The band is a dark island: only the wrapper knows its own colours.
  getComputedStyle: (element) => ({ getPropertyValue: (name) => (element === root ? "root" : " " + colours[root.theme][name] + " ") }),
  matchMedia: () => ({ matches: motion !== "full" }),
};
if (withChart !== "no") window.Chart = Chart;
class MutationObserver { constructor(fn) { observer = fn; } observe(target, options) { observer.options = options; } }
vm.runInNewContext(fs.readFileSync(file, "utf8"), { document, window, MutationObserver, JSON, Math, Date, Number });
const out = { created: charts.length, ready: classes.has("ready"), removed };
if (charts.length) {
  const chart = charts[0], set = chart.data.datasets[0], { x, y } = chart.options.scales;
  const paint = () => ({ line: set.borderColor, ring: set.pointBorderColor, fill: [...set.pointBackgroundColor],
                         ticks: [x.ticks.color, y.ticks.color], grid: [x.border.color, y.grid.color] });
  Object.assign(out, { readyFirst, type: chart.config.type, sets: chart.data.datasets.length, data: set.data, spanGaps: set.spanGaps, paint: paint(),
    animation: chart.options.animation, xType: x.type, bounds: x.bounds, precision: x.ticks.precision, radius: set.pointRadius,
    segments: set.data.slice(1).map((_, i) => set.segment.borderColor({ p0DataIndex: i, p1DataIndex: i + 1 }) || "line"),
    ticks: [20697, 0, 20512.5].map((v) => x.ticks.callback(v)), money: [1000000, 12345].map((v) => y.ticks.callback(v)),
    legend: chart.options.plugins.legend.display, observed: observer.options.attributeFilter });
  const t = chart.options.plugins.tooltip.callbacks;
  out.tooltip = set.data.map((_, i) => [t.title([{ dataIndex: i }]), t.label({ dataIndex: i }), t.afterLabel({ dataIndex: i })]);
  out.emptyTitle = t.title([]);
  root.theme = "light"; observer(); out.after = paint(); out.updates = chart.updates;
}
console.log(JSON.stringify(out));
"""


def point(day, date, minor, text, note="", incomplete=False):
    return {"day": day, "date": date, "minor": minor, "text": text, "note": note, "incomplete": incomplete}


POINTS = [
    point(20697, "2026-09-01", 10000, "TRY 100.00"),
    point(20699, "2026-09-03", 20000, "TRY 200.00", "Eski fiyat"),
    point(20700, "2026-09-04", 5000, "TRY 50.00", "Eksik: 1", True),
    point(20710, "2026-09-14", 9223372036854775807, "TRY 92,233,720,368,547,758.07"),
    point(20711, "2026-09-15", None, "Bilinmiyor", "Eksik: 2", True),
    point(20712, "2026-09-16", 21000, "TRY 210.00"),
    point(20713, "2026-09-17", 22000, "TRY 220.00"),
]


@pytest.fixture(autouse=True)
def _need_node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed (test tool only; the Python test image does not ship it)")


def run(tmp_path, points=POINTS, chart="yes", motion="reduced"):
    driver = tmp_path / "driver.js"
    driver.write_text(DRIVER)
    out = subprocess.run(["node", str(driver), str(APP / "static/prototype/history.js"), json.dumps({"points": points}), chart, motion],
                         capture_output=True, text=True, timeout=20, check=True, env={**os.environ, "TZ": "America/Los_Angeles"})
    return json.loads(out.stdout)


def test_points_sit_on_their_day_and_text_comes_from_the_server(tmp_path):
    result = run(tmp_path)
    assert (result["type"], result["sets"], result["xType"], result["bounds"], result["precision"]) == ("line", 1, "linear", "data", 0)
    assert result["ready"] and result["readyFirst"] and result["legend"] is False
    assert [p["x"] for p in result["data"]] == [p["day"] for p in POINTS]  # gaps in time stay gaps on the axis
    assert result["ticks"] == ["2026-09-01", "1970-01-01", ""]  # also in a browser west of UTC
    assert result["money"] == ["10,000", "123.45"]
    assert result["tooltip"] == [[p["date"], p["text"], p["note"]] for p in POINTS] and result["emptyTitle"] == ""


def test_incomplete_points_are_hollow_and_cut_the_line_on_both_sides(tmp_path):
    result = run(tmp_path)
    assert result["paint"]["fill"] == ["#d1", "#d1", "#ds", "#d1", "#ds", "#d1", "#d1"] and result["paint"]["ring"] == "#d1"
    cut = "transparent"
    assert result["segments"] == ["line", cut, cut, cut, cut, "line"]
    assert result["data"][4]["y"] is None and result["spanGaps"] is False  # an unknown subtotal has no mark at all


def test_a_hollow_point_stays_visible_among_many(tmp_path):
    many = [point(n, f"d{n}", 1, "x", incomplete=n == 20) for n in range(32)]
    radius = run(tmp_path, many)["radius"]
    assert radius[20] == 4 and set(radius[:20] + radius[21:]) == {2}
    assert set(run(tmp_path)["radius"]) == {4}


def test_theme_change_recolours_without_a_new_chart(tmp_path):
    result = run(tmp_path)
    assert result["observed"] == ["data-bs-theme"] and result["created"] == 1 and result["updates"] == ["none"]
    assert result["paint"]["ticks"] == ["#dm", "#dm"] and result["paint"]["grid"] == ["#db", "#db"]
    assert result["after"] == {"line": "#l1", "ring": "#l1", "ticks": ["#lm", "#lm"], "grid": ["#lb", "#lb"],
                               "fill": ["#l1", "#l1", "#ls", "#l1", "#ls", "#l1", "#l1"]}


def test_animation_only_without_reduced_motion(tmp_path):
    assert run(tmp_path)["animation"] is False
    assert run(tmp_path, motion="full")["animation"] == {"duration": 500}


def test_without_a_working_chart_the_box_stays_hidden(tmp_path):
    assert run(tmp_path, chart="no") == {"created": 0, "ready": False, "removed": []}
    assert run(tmp_path, chart="throws") == {"created": 0, "ready": False, "removed": ["ready"]}

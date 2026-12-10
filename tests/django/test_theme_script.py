"""TASK-039: run the real theme.js under node with stubbed browser objects. Node is a test tool only."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

APP = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app"
DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const [file, mode, stored] = process.argv.slice(2);
const store = {}; let clicks = [];
const localStorage = {
  getItem() { if (mode === "get-throws") throw new Error("denied"); return stored === "" ? null : stored; },
  setItem(key, value) { if (mode === "set-throws") throw new Error("denied"); store[key] = value; },
};
const root = { dataset: {} };
const button = { hidden: true, attrs: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(_, fn) { clicks.push(fn); } };
const document = { readyState: "complete", documentElement: root, getElementById: (id) => (id === "theme-toggle" ? button : null),
                   addEventListener() {} };
vm.runInNewContext(fs.readFileSync(file, "utf8"), { document, window: { localStorage } });
const result = { initial: root.dataset.bsTheme, hidden: button.hidden, pressed: button.attrs["aria-pressed"] };
clicks[0](); result.after = root.dataset.bsTheme; result.store = store;
clicks[0](); result.again = root.dataset.bsTheme;
console.log(JSON.stringify(result));
"""


def run(tmp_path, mode, stored=""):
    driver = tmp_path / "driver.js"
    driver.write_text(DRIVER)
    out = subprocess.run(["node", str(driver), str(APP / "static/prototype/theme.js"), mode, stored],
                         capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


@pytest.fixture(autouse=True)
def _need_node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed (test tool only; the Python test image does not ship it)")


@pytest.mark.parametrize("stored, expected", [("", "dark"), ("light", "light"), ("dark", "dark"), ("junk", "dark")])
def test_initial_theme_is_the_valid_stored_choice_else_dark(tmp_path, stored, expected):
    result = run(tmp_path, "normal", stored)
    assert result["initial"] == expected and result["hidden"] is False
    assert result["pressed"] == str(expected == "dark").lower()


def test_unreadable_storage_still_defaults_to_dark(tmp_path):
    assert run(tmp_path, "get-throws")["initial"] == "dark"


def test_toggle_flips_stores_and_survives_unwritable_storage(tmp_path):
    flipped = run(tmp_path, "normal", "")
    assert (flipped["after"], flipped["again"]) == ("light", "dark")
    assert flipped["store"] == {"finance-tracker-theme": "dark"}
    blocked = run(tmp_path, "set-throws", "")
    assert (blocked["after"], blocked["again"]) == ("light", "dark") and blocked["store"] == {}

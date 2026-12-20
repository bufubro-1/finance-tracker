"""TASK-004B: run the real holdings.js under node with stubbed browser objects. Node is a test tool only."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

APP = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app"
DRIVER = r"""
const fs = require("fs"), vm = require("vm");
const [file, specJson] = process.argv.slice(2);
const spec = JSON.parse(specJson);
let focused = null;

function makeRow(cfg, index) {
  const listeners = {};
  const asset = {
    value: cfg.asset || "",
    addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
    dispatch(type) { (listeners[type] || []).forEach((fn) => fn()); },
    focus() { focused = index; },
  };
  const karat = { value: cfg.karat || "22", disabled: false };
  const karatListeners = {};
  karat.addEventListener = (type, fn) => { (karatListeners[type] = karatListeners[type] || []).push(fn); };
  karat.dispatch = (type) => { (karatListeners[type] || []).forEach((fn) => fn()); };
  const karatField = { hidden: false };
  const quantity = { value: cfg.quantity || "" };
  const current = { hidden: true, textContent: "" };
  const row = {
    hidden: false,
    dataset: cfg.error ? { hasError: "true" } : {},
    _asset: asset,
    _karat: karat,
    _karatField: karatField,
    _quantity: quantity,
    _current: current,
    querySelector(sel) {
      if (sel === "[data-holding-asset]") return asset;
      if (sel === "[data-karat-field]") return karatField;
      if (sel === "[data-holding-karat]") return karat;
      if (sel === "[data-holding-quantity]") return quantity;
      if (sel === "[data-holding-current]") return current;
      return null;
    },
  };
  return row;
}

const rows = spec.rows.map(makeRow);
const buttonListeners = {};
const button = {
  hidden: true,
  addEventListener(type, fn) { (buttonListeners[type] = buttonListeners[type] || []).push(fn); },
  click() { (buttonListeners.click || []).forEach((fn) => fn()); },
};
const formErrors = spec.formErrors ? { focus() { focused = "form-errors"; } } : null;
const holdingsScript = spec.currentHoldings ? { textContent: JSON.stringify(spec.currentHoldings) } : null;
const document = {
  readyState: "complete",
  querySelectorAll(sel) { return sel === "[data-holding-row]" ? rows : []; },
  querySelector(sel) { return sel === ".form-errors" ? formErrors : null; },
  getElementById(id) {
    if (id === "add-holding") return button;
    if (id === "current-holdings") return holdingsScript;
    return null;
  },
  addEventListener() {},
};

vm.runInNewContext(fs.readFileSync(file, "utf8"), { document });

function snapshot() {
  return {
    rows: rows.map((r) => ({
      hidden: r.hidden,
      karatHidden: r._karatField.hidden,
      karatDisabled: r._karat.disabled,
      karatValue: r._karat.value,
      currentHidden: r._current.hidden,
      currentText: r._current.textContent,
    })),
    buttonHidden: button.hidden,
    focused,
  };
}

const states = [snapshot()];
for (const action of spec.actions || []) {
  if (action.type === "change") {
    const row = rows[action.row];
    row._asset.value = action.asset;
    if (action.karat !== undefined) row._karat.value = action.karat;
    row._asset.dispatch("change");
  } else if (action.type === "karat") {
    const row = rows[action.row];
    row._karat.value = action.karat;
    row._karat.dispatch("change");
  } else if (action.type === "add") {
    button.click();
  }
  states.push(snapshot());
}
console.log(JSON.stringify(states));
"""


def run(tmp_path, rows, actions=(), *, form_errors=False, current_holdings=None):
    driver = tmp_path / "driver.js"
    driver.write_text(DRIVER)
    spec = json.dumps({
        "rows": rows, "actions": list(actions),
        "formErrors": form_errors, "currentHoldings": current_holdings,
    })
    out = subprocess.run(
        ["node", str(driver), str(APP / "static/prototype/holdings.js"), spec],
        capture_output=True, text=True, timeout=20, check=True,
    )
    return json.loads(out.stdout)


@pytest.fixture(autouse=True)
def _need_node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed (test tool only; the Python test image does not ship it)")


def test_only_first_row_is_visible_and_karat_hidden_disabled_by_default(tmp_path):
    [initial] = run(tmp_path, [{} for _ in range(5)])
    assert [r["hidden"] for r in initial["rows"]] == [False, True, True, True, True]
    assert all(r["karatHidden"] and r["karatDisabled"] for r in initial["rows"])
    assert initial["buttonHidden"] is False


@pytest.mark.parametrize("coin", ["gold:ceyrek", "gold:yarim", "gold:tam"])
@pytest.mark.parametrize("non_coin", ["currency:TRY", "currency:EUR", "gold:gram", ""])
def test_coin_shows_and_enables_karat_and_non_coin_hides_and_disables_it(tmp_path, coin, non_coin):
    states = run(tmp_path, [{} for _ in range(5)], [
        {"type": "change", "row": 0, "asset": coin, "karat": "14"},
        {"type": "change", "row": 0, "asset": non_coin},
        {"type": "change", "row": 0, "asset": coin},
    ])
    assert states[0]["rows"][0]["karatHidden"] is True and states[0]["rows"][0]["karatDisabled"] is True
    assert states[1]["rows"][0]["karatHidden"] is False and states[1]["rows"][0]["karatDisabled"] is False
    assert states[2]["rows"][0]["karatHidden"] is True and states[2]["rows"][0]["karatDisabled"] is True
    assert states[2]["rows"][0]["karatValue"] == "22"
    assert states[3]["rows"][0]["karatHidden"] is False and states[3]["rows"][0]["karatDisabled"] is False
    assert states[3]["rows"][0]["karatValue"] == "22"


def test_non_coin_row_resets_karat_to_22_after_failed_post_while_coin_keeps_choice(tmp_path):
    # After a failed POST, omitted disabled karats render without selected and default to "14" in the browser.
    rows = [
        {"asset": "gold:ceyrek", "karat": "14", "quantity": "2"},
        {"asset": "", "karat": "14"},
        {"asset": "currency:TRY", "karat": "14", "quantity": "100"},
    ]
    states = run(tmp_path, rows, [
        {"type": "add"},
        {"type": "change", "row": 1, "asset": "gold:tam"},
    ], form_errors=True)
    assert states[0]["focused"] == "form-errors"
    assert states[0]["rows"][0]["karatValue"] == "14"
    assert states[0]["rows"][1]["karatValue"] == "22"
    assert states[0]["rows"][2]["karatValue"] == "22"
    assert states[1]["focused"] == 1 and states[1]["rows"][1]["karatValue"] == "22"
    assert states[2]["rows"][1]["karatHidden"] is False and states[2]["rows"][1]["karatDisabled"] is False
    assert states[2]["rows"][1]["karatValue"] == "22"


def test_add_button_reveals_rows_moves_focus_and_hides_after_last_row(tmp_path):
    states = run(tmp_path, [{} for _ in range(5)], [{"type": "add"} for _ in range(4)])
    for step in range(1, 5):
        expected_hidden = [i > step for i in range(5)]
        assert [r["hidden"] for r in states[step]["rows"]] == expected_hidden
        assert states[step]["focused"] == step
        assert states[step]["rows"][step]["karatHidden"] is True
        assert states[step]["rows"][step]["karatDisabled"] is True
        assert states[step]["buttonHidden"] is (step == 4)


def test_rows_with_values_or_errors_stay_visible_on_load(tmp_path):
    rows = [
        {"asset": "gold:ceyrek", "quantity": "2"},
        {},
        {"asset": "currency:TRY", "quantity": "100"},
        {"quantity": "5"},
        {"error": True},
    ]
    initial, after_add = run(tmp_path, rows, [{"type": "add"}])
    assert [r["hidden"] for r in initial["rows"]] == [False, True, False, False, False]
    assert initial["rows"][0]["karatHidden"] is False and initial["rows"][0]["karatDisabled"] is False
    assert initial["rows"][2]["karatHidden"] is True and initial["rows"][2]["karatDisabled"] is True
    assert initial["buttonHidden"] is False
    assert [r["hidden"] for r in after_add["rows"]] == [False, False, False, False, False]
    assert after_add["focused"] == 1 and after_add["buttonHidden"] is True
    assert after_add["rows"][1]["karatHidden"] is True and after_add["rows"][1]["karatDisabled"] is True
    [all_filled] = run(tmp_path, [{"asset": "gold:gram", "quantity": "1"} for _ in range(5)])
    assert [r["hidden"] for r in all_filled["rows"]] == [False, False, False, False, False]
    assert all_filled["buttonHidden"] is True


def test_current_quantity_hint_shows_and_updates_when_asset_or_karat_changes(tmp_path):
    current = {"currency:TRY": "212 TRY", "gold:ceyrek:22": "2 çeyrek altın (22 ayar)"}
    states = run(tmp_path, [{} for _ in range(5)], [
        {"type": "change", "row": 0, "asset": "currency:TRY"},
        {"type": "change", "row": 0, "asset": "currency:EUR"},
        {"type": "change", "row": 0, "asset": "gold:ceyrek"},
        {"type": "karat", "row": 0, "karat": "14"},
        {"type": "change", "row": 0, "asset": ""},
    ], current_holdings=current)
    assert states[0]["rows"][0]["currentHidden"] is True and states[0]["rows"][0]["currentText"] == ""
    assert states[1]["rows"][0]["currentHidden"] is False and states[1]["rows"][0]["currentText"] == "Şu an: 212 TRY"
    assert states[2]["rows"][0]["currentHidden"] is False and states[2]["rows"][0]["currentText"] == "Şu an: yok"
    assert states[3]["rows"][0]["currentHidden"] is False
    assert states[3]["rows"][0]["currentText"] == "Şu an: 2 çeyrek altın (22 ayar)"
    assert states[4]["rows"][0]["currentHidden"] is False and states[4]["rows"][0]["currentText"] == "Şu an: yok"
    assert states[5]["rows"][0]["currentHidden"] is True and states[5]["rows"][0]["currentText"] == ""

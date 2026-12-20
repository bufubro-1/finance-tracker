/* Progressive disclosure for holding rows, coin karat inputs and server-provided current hints. No amounts are calculated here. */
(() => {
  "use strict";
  const COINS = new Set(["gold:ceyrek", "gold:yarim", "gold:tam"]);

  function readCurrentHoldings() {
    const source = document.getElementById("current-holdings");
    if (!source) return {};
    try {
      return JSON.parse(source.textContent) || {};
    } catch (_) {
      return {};
    }
  }

  function syncKarat(row) {
    const asset = row.querySelector("[data-holding-asset]");
    const field = row.querySelector("[data-karat-field]");
    const karat = row.querySelector("[data-holding-karat]");
    if (!asset || !field || !karat) return;
    const isCoin = COINS.has(asset.value);
    field.hidden = !isCoin;
    karat.disabled = !isCoin;
    if (!isCoin) karat.value = "22";
  }

  function syncCurrent(row, currentHoldings) {
    const asset = row.querySelector("[data-holding-asset]");
    const karat = row.querySelector("[data-holding-karat]");
    const hint = row.querySelector("[data-holding-current]");
    if (!asset || !hint) return;
    if (!asset.value) {
      hint.textContent = "";
      hint.hidden = true;
      return;
    }
    const key = COINS.has(asset.value) && karat ? `${asset.value}:${karat.value}` : asset.value;
    const value = Object.prototype.hasOwnProperty.call(currentHoldings, key) ? currentHoldings[key] : "";
    hint.textContent = value ? `Şu an: ${value}` : "Şu an: yok";
    hint.hidden = false;
  }

  function keepVisible(row, index) {
    if (index === 0) return true;
    const asset = row.querySelector("[data-holding-asset]");
    const quantity = row.querySelector("[data-holding-quantity]");
    return Boolean(
      (asset && asset.value) ||
      (quantity && quantity.value.trim()) ||
      (row.dataset && row.dataset.hasError === "true")
    );
  }

  function setup() {
    const rows = Array.from(document.querySelectorAll("[data-holding-row]"));
    const button = document.getElementById("add-holding");
    if (!rows.length) return;
    const currentHoldings = readCurrentHoldings();

    function syncButton() {
      if (button) button.hidden = !rows.some((row) => row.hidden);
    }

    rows.forEach((row, index) => {
      row.hidden = !keepVisible(row, index);
      syncKarat(row);
      syncCurrent(row, currentHoldings);
      const asset = row.querySelector("[data-holding-asset]");
      const karat = row.querySelector("[data-holding-karat]");
      if (asset) {
        asset.addEventListener("change", () => {
          syncKarat(row);
          syncCurrent(row, currentHoldings);
        });
      }
      if (karat) {
        karat.addEventListener("change", () => syncCurrent(row, currentHoldings));
      }
    });
    syncButton();
    const errors = document.querySelector(".form-errors");
    if (errors) errors.focus();

    if (button) {
      button.addEventListener("click", () => {
        const next = rows.find((row) => row.hidden);
        if (!next) return;
        next.hidden = false;
        syncKarat(next);
        syncCurrent(next, currentHoldings);
        syncButton();
        const asset = next.querySelector("[data-holding-asset]");
        if (asset) asset.focus();
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setup, { once: true });
  } else {
    setup();
  }
})();

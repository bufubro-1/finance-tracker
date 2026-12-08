"use strict";

// Runs one WebAuthn ceremony, then submits the result with the ordinary CSRF-protected form.
// Converts base64url by hand: parse*FromJSON/toJSON are missing from some browsers and extensions.
(() => {
  const form = document.querySelector("form[data-webauthn]");
  if (!form) return;
  const create = form.dataset.webauthn === "create";
  const button = form.querySelector("button[type=submit]");
  const status = form.querySelector("[data-webauthn-status]");
  const decode = (text) =>
    Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const encode = (buffer) =>
    btoa(String.fromCharCode(...new Uint8Array(buffer)))
      .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const withBytes = (list) => (list || []).map((item) => ({ ...item, id: decode(item.id) }));

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    status.textContent = "";
    try {
      const options = JSON.parse(document.getElementById("webauthn-options").textContent);
      options.challenge = decode(options.challenge);
      if (create) {
        options.user.id = decode(options.user.id);
        options.excludeCredentials = withBytes(options.excludeCredentials);
      } else {
        options.allowCredentials = withBytes(options.allowCredentials);
      }
      const credential = await navigator.credentials[create ? "create" : "get"]({ publicKey: options });
      const fields = create
        ? ["clientDataJSON", "attestationObject"]
        : ["clientDataJSON", "authenticatorData", "signature", "userHandle"];
      const response = {};
      for (const field of fields) {
        if (credential.response[field]) response[field] = encode(credential.response[field]);
      }
      form.elements.credential.value = JSON.stringify(
        { id: credential.id, rawId: encode(credential.rawId), type: credential.type, response });
      form.submit();
    } catch {
      button.disabled = false;
      status.textContent = "Anahtar işlemi tamamlanamadı. Tekrar deneyin.";
    }
  });
})();

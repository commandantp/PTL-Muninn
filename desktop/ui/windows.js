"use strict";

const windows = (() => {
  const available = window.__TAURI__ && navigator.userAgent.includes("Windows");
  const invoke = (action) => window.__TAURI__.core.invoke("desktop_action", { action });
  let card, original, daily, checking = false, release = "", result = "";
  const signedUpdate = version => window.__TAURI__.core.invoke("signed_update", { version });
  let info = null, installing = false;
  const idle = () => !S.working && !S.learning && !S.firstSetup &&
    ["settings", "card", "home", "done", "stopped"].includes(S.screen);
  const automatic = () => store.get("daily") === "yes";

  async function check() {
    if (!info || checking || installing) return;
    checking = true;
    result = "";
    if (S.screen === "settings") render();
    try {
      release = info.signed ? await signedUpdate(null) : await invoke("updates");
      result = release ? "" : "windows.current";
      store.set("checked", String(Date.now()));
      store.set("release", release);
      store.set("checkedVersion", info.version);
    } catch {
      release = "";
      store.set("release", "");
      result = "windows.error";
    }
    checking = false;
    render();
  }

  function offer() {
    if (!release || !idle() || checking || installing) return;
    if (!info.signed) return bridge.openUrl("releases");
    const version = release;
    const dialog = h("dialog.panel", { "aria-labelledby": "update-title" },
      h("h2", { id: "update-title" }, "PTL Muninn " + version),
      h("p", { role: "status" }, t("windows.confirm")),
      h(".actions", {},
        h("button.btn", { autofocus: true, onclick: () => dialog.close() }, t("common.cancel")),
        h("button.btn.main", { onclick: async () => {
          if (!idle() || installing || checking || version !== release) return dialog.close();
          S.working = installing = true;
          dialog.querySelector(".actions").hidden = true;
          dialog.querySelector("p").textContent = t("windows.installing");
          try {
            await signedUpdate(version);
          } catch {
            dialog.querySelector("p").textContent = t("windows.failed");
            dialog.querySelector(".actions").replaceChildren(
              h("button.btn", { onclick: () => dialog.close() }, t("common.back")));
            dialog.querySelector(".actions").hidden = false;
          } finally {
            S.working = installing = false;
            render();
          }
        } }, t("windows.install"))));
    dialog.addEventListener("cancel", e => { if (installing) e.preventDefault(); });
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
  }

  function scheduled() {
    if (automatic() && Date.now() - Number(store.get("checked")) >= 86400000) check();
  }

  return {
    async start() {
      if (!available) return;
      info = await invoke("info").catch(() => null);
      if (!info) return;
      if (store.get("checkedVersion") === info.version) release = store.get("release") || "";
      else store.set("checked", "0");
      scheduled();
      setInterval(scheduled, 3600000);
    },
    async load() {
      if (!available) return;
      original = card = await invoke("status").catch(() => null);
      daily = automatic();
    },
    async save() {
      if (!available || (S.firstSetup && !S.tour)) return true;
      if (original !== card) {
        try {
          original = await invoke(card ? "enable" : "disable");
          if (original !== card) throw Error();
        } catch {
          S.settingsError = t("failure.ui.auto_open");
          return false;
        }
      }
      store.set("daily", daily ? "yes" : "no");
      scheduled();
      return true;
    },
    badge() {
      if (available && release && idle() && !checking) document.getElementById("header").append(
        h("button.btn.small", { onclick: offer }, "↑ " + release));
    },
    controls() {
      if (!available) return null;
      const toggle = (label, checked, onchange) => h("label.check", {},
        h("input", { type: "checkbox", checked, disabled: checked === null, onchange }), t(label));
      return h(".panel.stack", {},
        toggle("settings.card_opens", card, e => { card = e.target.checked; }),
        h(".sub", {}, t(card === null ? "failure.ui.auto_open" : "windows.startup")),
        toggle("settings.updates", daily, e => { daily = e.target.checked; }),
        h(".sub", {}, info?.signed ? t("settings.updates.help", { version: info.version }) : t("windows.notice")),
        h(".check", {}, h("button.btn.small", { disabled: !info || checking || S.working, onclick: check }, t("settings.updates.check_now")),
          h("span.sub", { role: "status" }, checking ? "…" : result ? t(result) : release)));
    },
  };
})();

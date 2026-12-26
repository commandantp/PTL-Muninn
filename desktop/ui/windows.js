"use strict";

const windows = (() => {
  const available = window.__TAURI__ && navigator.userAgent.includes("Windows");
  const invoke = (action) => window.__TAURI__.core.invoke("desktop_action", { action });
  let card, original, daily, checking = false, release = "", result = "";
  const automatic = () => store.get("daily") === "yes";

  async function check() {
    if (checking) return;
    checking = true;
    result = "";
    if (S.screen === "settings") render();
    try {
      release = await invoke("updates");
      result = release ? "" : "windows.current";
      store.set("checked", String(Date.now()));
      store.set("release", release);
    } catch { result = "windows.error"; }
    checking = false;
    render();
  }

  function scheduled() {
    if (automatic() && Date.now() - Number(store.get("checked")) >= 86400000) check();
  }

  return {
    start() {
      if (!available) return;
      release = store.get("release") || "";
      scheduled();
      setInterval(scheduled, 3600000);
    },
    async load() {
      if (!available) return;
      original = card = await invoke("status").catch(() => null);
      daily = automatic();
    },
    async save() {
      if (!available || S.firstSetup) return true;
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
      if (available && release) document.getElementById("header").append(
        h("button.btn.small", { onclick: () => bridge.openUrl("releases") }, "↑ " + release));
    },
    controls() {
      if (!available) return null;
      const toggle = (label, checked, onchange) => h("label.check", {},
        h("input", { type: "checkbox", checked, disabled: checked === null, onchange }), t(label));
      return h(".panel.stack", {},
        toggle("settings.card_opens", card, e => { card = e.target.checked; }),
        h(".sub", {}, t(card === null ? "failure.ui.auto_open" : "windows.startup")),
        toggle("settings.updates", daily, e => { daily = e.target.checked; }),
        h(".sub", {}, t("windows.notice")),
        h(".check", {}, h("button.btn.small", { disabled: checking, onclick: check }, t("settings.updates.check_now")),
          h("span.sub", { role: "status" }, checking ? "…" : result ? t(result) : release)));
    },
  };
})();

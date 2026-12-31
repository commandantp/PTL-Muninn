"use strict";
/* The engine and the system, seen from the window. In the app, through Tauri. In a
   browser, for work on the screens only, through desktop/tools/dev.py. */

class EngineError extends Error {
  constructor(error) {
    super(error.message || "");
    this.code = error.code || "";
    this.details = error.details || {};
  }
}

const bridge = (() => {
  const tauri = window.__TAURI__;
  const waiting = new Map();
  let nextId = 0;
  let ended = null;
  // While one of these is answered, the computer does not go to sleep by itself.
  const LONG = new Set(["run", "resume", "confirm_copies", "learn"]);
  let copying = 0;
  function keepAwake(change) {
    const before = copying > 0;
    copying += change;
    if (tauri && before !== copying > 0) tauri.core.invoke("keep_awake", { on: copying > 0 }).catch((e) => console.error(e));
  }

  function receive(line) {
    let message;
    try { message = JSON.parse(line); } catch { return; }
    const one = waiting.get(message.id);
    if (!one) return;
    if (message.event) { one.onEvent?.(message.data || {}); return; }
    waiting.delete(message.id);
    if (message.ok) one.resolve(message.result);
    else one.reject(new EngineError(message.error || {}));
  }

  function stopped(error) {
    ended = error || { code: "engine_stopped", message: "The engine stopped." };
    for (const one of waiting.values()) one.reject(new EngineError(ended));
    waiting.clear();
  }

  async function send(object) {
    const line = JSON.stringify(object);
    if (tauri) await tauri.core.invoke("engine_send", { line });
    else {
      const answer = await fetch("/send", { method: "POST", body: line });
      if (!answer.ok) throw new Error("dev server: " + answer.status);
    }
  }

  return {
    async start() {
      if (tauri) {
        await tauri.event.listen("engine-line", (e) => receive(e.payload));
        await tauri.event.listen("engine-ended", (e) => stopped(e.payload));
        try { await tauri.core.invoke("engine_start"); }
        catch (error) { stopped(typeof error === "object" ? error : { code: "no_python", message: String(error) }); }
      } else {
        const lines = new EventSource("/lines");
        lines.onmessage = (e) => receive(e.data);
        await new Promise((resolve) => { lines.onopen = resolve; });
      }
    },
    call(method, params = {}, onEvent = null, onStart = null) {
      if (ended) return Promise.reject(new EngineError(ended));
      const id = ++nextId;
      const long = LONG.has(method);
      if (long) keepAwake(1);
      const answer = new Promise((resolve, reject) => {
        waiting.set(id, { resolve, reject, onEvent });
        onStart?.(id);
        send({ id, method, params }).catch((error) => {
          if (waiting.delete(id)) reject(new EngineError({ code: "engine_stopped", message: String(error) }));
        });
      });
      return long ? answer.finally(() => keepAwake(-1)) : answer;
    },
    cancel(id) { send({ id: ++nextId, method: "cancel", params: { id } }).catch(() => {}); },
    openPath: (root, path = "") => tauri ? tauri.core.invoke("open_path", { root, path }) : Promise.resolve(console.log("open", root, path)),
    openUrl: (which) => tauri ? tauri.core.invoke("open_url", { which }) : Promise.resolve(console.log("url", which)),
    report: (message) => tauri ? tauri.core.invoke("report_problem", { message }) : Promise.resolve(console.log("report", message)),
    eject: (root) => tauri ? tauri.core.invoke("eject", { root }) : Promise.reject(new Error("not here")),
    chooseFolder: (start = "") => tauri ? tauri.core.invoke("choose_folder", { start }) : Promise.resolve(prompt("Folder", start)),
  };
})();

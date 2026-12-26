"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

async function app(signed, daily = true, fail = false) {
  const calls = [], header = [], dialogs = [], S = { screen: "home" };
  const store = new Map([["daily", daily ? "yes" : "no"]]);
  const invoke = async (command, args) => {
    calls.push([command, args.action ?? args.version]);
    if (args.action === "info") return { version: "1.0.3", signed };
    if (command === "signed_update" && fail) throw Error();
    return "1.1.0";
  };
  const ctx = vm.createContext({
    window: { __TAURI__: { core: { invoke } } }, navigator: { userAgent: "Windows" },
    S, store, render() {}, setInterval() {}, t: key => key,
    bridge: { openUrl: url => calls.push(["browse", url]) },
    document: { getElementById: () => header, body: { append: d => dialogs.push(d) } },
    h: (tag, props, ...children) => ({
      tag, props, children, showModal() {}, close() {}, addEventListener() {},
      querySelector: selector => children[selector === "p" ? 1 : 2],
    }),
  });
  header.append = item => header.push(item);
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/windows.js"), "utf8"), ctx);
  const win = vm.runInContext("windows", ctx);
  await win.start();
  await new Promise(setImmediate); // Let the background check finish.
  win.badge();
  return { calls, header, dialogs, S, win };
}

test("no release request until opted in", async () => {
  const { calls } = await app(true, false);
  assert.deepEqual(calls, [["desktop_action", "info"]]);
});

test("preview can only open the releases page", async () => {
  const { header, calls, dialogs } = await app(false);
  header[0].props.onclick();
  assert.equal(dialogs.length, 0);
  assert.deepEqual(calls.at(-1), ["browse", "releases"]);
});

test("signed check failure never switches to the unsigned preview path", async () => {
  const { header, calls } = await app(true, true, true);
  assert.equal(header.length, 0);
  assert.deepEqual(calls, [["desktop_action", "info"], ["signed_update", null]]);
});

test("installation needs an idle window and a second click on the offered version", async () => {
  const { calls, header, dialogs, S } = await app(true);
  S.screen = "running";
  header[0].props.onclick();
  assert.equal(dialogs.length, 0);
  S.screen = "home";
  header[0].props.onclick();
  assert.deepEqual(calls.at(-1), ["signed_update", null]);
  const confirm = dialogs[0].children[2].children[1];
  await confirm.props.onclick();
  assert.deepEqual(calls.at(-1), ["signed_update", "1.1.0"]);
  assert.equal(S.working, false);
});

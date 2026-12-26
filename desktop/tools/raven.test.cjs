"use strict";

// Run with node --test desktop/tools/raven.test.cjs. No browser or real drives.
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

function visit(motion) {
  const values = new Map(), handlers = {}, animations = [];
  const node = () => ({
    children: [], style: {}, classList: { add() {}, toggle() {} }, setAttribute() {}, append() {},
    getAnimations: () => [], animate: (...args) => animations.push(args),
    getBoundingClientRect: () => ({ left: 0 }), addEventListener: (key, fn) => { handlers[key] = fn; },
  });
  const bird = { ...node(), firstChild: node() };
  const ctx = vm.createContext({
    matchMedia: () => ({ matches: !motion, addEventListener() {} }),
    addEventListener() {}, setTimeout() {}, clearTimeout() {}, performance,
    store: { get: key => values.get(key), set: (key, value) => values.set(key, value) },
    S: { screen: "card" }, drawn: "reading", document: { querySelector: () => bird },
    icon: () => bird, h: node, main: { querySelector: node }, cardHasNew: () => true,
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/raven.js"), "utf8"), ctx);
  vm.runInContext("placeRaven(main)", ctx);
  return { handlers, animations, ctx };
}

test("a click moves the perched raven without any engine calls", () => {
  const { handlers, animations } = visit(true);
  handlers.click({ clientX: 2 });
  assert.equal(animations.length, 1);
  assert.equal(animations[0][1].duration, 470);
});

test("reduced motion leaves the bird still", () => {
  const { handlers, animations } = visit(false);
  assert.equal(handlers.click, undefined);
  assert.equal(animations.length, 0);
});

test("Huginn visits on the first eligible copy and never twice in an hour", () => {
  const { ctx } = visit(true);
  assert.equal(vm.runInContext("visitHuginn()", ctx), true);
  assert.equal(vm.runInContext("visitHuginn()", ctx), false);
  assert.equal(vm.runInContext("visitHuginn()", ctx), false);
});

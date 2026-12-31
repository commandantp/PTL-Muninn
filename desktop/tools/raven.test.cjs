"use strict";

// Run with node --test desktop/tools/raven.test.cjs. No browser or real drives.
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
// Git may write the files with Windows line ends.
const read = file => fs.readFileSync(path.join(__dirname, file), "utf8").replace(/\r\n/g, "\n");
const source = name => read("../ui/" + name + ".js");

function visit(motion) {
  const values = new Map(), handlers = {}, animations = [];
  const node = () => ({
    children: [], style: {}, classList: { add() {}, toggle() {} }, setAttribute() {}, append() {},
    getAnimations: () => [], animate: (...args) => animations.push(args), appendChild(part) { this.children.push(part); return part; },
    getBoundingClientRect: () => ({ left: 0 }), addEventListener: (key, fn) => { handlers[key] = fn; },
  });
  const bird = { ...node(), firstChild: node() };
  const ctx = vm.createContext({
    matchMedia: () => ({ matches: !motion, addEventListener() {} }),
    addEventListener() {}, setTimeout() {}, clearTimeout() {}, performance,
    store: { get: key => values.get(key), set: (key, value) => values.set(key, value) },
    S: { screen: "card" }, drawn: "reading", document: { querySelector: () => bird, createElementNS: node },
    icon: () => bird, h: node, main: { querySelector: node }, cardHasNew: () => true,
  });
  for (const name of ["raven", "raven_rig"]) vm.runInContext(source(name), ctx);
  vm.runInContext("placeRaven(main)", ctx);
  return { handlers, animations, ctx, bird };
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

test("welcome follows the Mac arc, rests on the drive and returns to the card", () => {
  const ctx = vm.createContext({});
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/welcome.js"), "utf8"), ctx);
  const pose = t => ctx.welcomePose(t);
  assert.equal(pose(0).x, 66);
  assert.equal(pose(0).y, 84.8);
  assert.equal(pose(2.53).x, 333.5);
  assert.equal(pose(3).profile, 1);
  assert.equal(pose(3).warm, 1);
  assert.equal(pose(5.86).x, 66);
  assert.deepEqual(pose(6.7), pose(0));
  assert.deepEqual(pose(9.9), pose(0));
  assert.ok(pose(1.38).x > 66 && pose(1.38).x < 333.5);
});

// The numbers are those of the Mac app, so the two birds stay one bird.
const swift = name => read("../../app/Sources/PTLMuninn/" + name + ".swift");
const numbers = text => text.match(/-?\d+(\.\d+)?/g).map(Number);

test("the raven is drawn with the outlines of the Mac app", () => {
  const { ctx } = visit(true), rigSource = source("raven_rig"), mac = swift("WelcomeRaven");
  const drawn = numbers(vm.runInContext("flight", ctx)).map(n => n.toFixed(1));
  const logo = swift("Raven").match(/let drawing = """([\s\S]*?)"""/)[1];
  assert.deepEqual(drawn, numbers(logo).map(n => n.toFixed(1)));
  for (const name of ["sideHead", "sideTail"]) {
    const lines = mac.match(new RegExp(`static let ${name}: Outline = \\[([\\s\\S]*?)\\n {4}\\]\\n`))[1];
    const ported = rigSource.match(new RegExp(`const ${name} = \\[([\\s\\S]*?)\\];`))[1];
    assert.deepEqual(numbers(ported), numbers(lines.replace(/\/\/.*/g, "")), name);
  }
});

test("perched, the bird has a face, folded wings and its feet on the edge", () => {
  const { bird, ctx } = visit(true);
  const pose = changes => vm.runInContext(`rig.parts(rig.perched(${JSON.stringify(changes)}))`, ctx);
  const colors = parts => Array.from(parts, p => p.color);
  assert.equal(bird.children.length, pose({}).length);
  assert.equal(colors(pose({})).filter(c => c === "eye").length, 2);
  assert.equal(colors(pose({ look: 0 })).filter(c => c === "eye").length, 1);
  assert.ok(colors(pose({})).includes("beak") && colors(pose({})).includes("feather"));
  // The body sinks and the whole bird is moved down as much: its feet do not move.
  const feet = dip => numbers(pose({ dip }).find(p => p.width === 12).d.split("L")[1])[1] + dip;
  assert.equal(feet(0), 148);
  assert.equal(feet(19), 148);
  for (const changes of [{ look: .5, tilt: .3 }, { tuck: 1, fluff: .4, blink: 0, dip: 6 }, { fold: .3, fan: 1, legs: .5, profile: .5 }])
    for (const part of pose(changes)) assert.doesNotMatch(part.d, /NaN|Infinity|undefined/);
});

test("in the card, the bird is the logo itself", () => {
  const { ctx } = visit(true);
  const parts = vm.runInContext("rig.parts(rig.pose({}))", ctx);
  assert.equal(parts.length, 1);
  assert.deepEqual(numbers(parts[0].d).map((n, i) => (n + (i % 2 ? 610 : 512)).toFixed(1)),
    numbers(vm.runInContext("flight", ctx)).map(n => n.toFixed(1)));
});

test("wing movement leaves the crown and tail of the rune in place", () => {
  const { ctx } = visit(true);
  const shape = vm.runInContext("sweptOutline(1, .9)", ctx);
  assert.match(shape, /M 512.0 406.3/);
  assert.match(shape, /L 512.0 813.7/);
  assert.doesNotMatch(shape, /NaN|Infinity/);
  assert.notEqual(shape, vm.runInContext("flight", ctx));
});

test("a settings tour keeps the draft and allows return even with a drive away", () => {
  const ctx = vm.createContext({ render() {}, clearTimeout() {}, setTimeout() {} });
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/model.js"), "utf8"), ctx);
  const run = script => vm.runInContext(script, ctx);
  run('S.screen = "settings"; S.returnTo = "home"; S.draft = { working_drive: {name: "away"} };');
  run('S.shown = { issues: [], drives: [{role: "working", connected: false}] };');
  const draft = run("S.draft");
  run("tourSetup(); finishWelcome()");
  assert.equal(run("S.setupStep"), 1);
  assert.equal(run("drivesChosen()"), true);
  run("S.setupStep = 2; closeSettings(); closeSettings()");
  assert.equal(run("S.screen"), "welcome");
  run("endTour()");
  assert.equal(run("S.screen"), "settings");
  assert.equal(run("S.tour"), false);
  assert.equal(run("S.firstSetup"), false);
  assert.equal(run("S.draft"), draft);
  assert.equal(run("S.returnTo"), "home");
});

test("copy follows the engine, loops once and drops immediately on retry", () => {
  const { ctx } = visit(true);
  const bar = vm.runInContext("new BarFlight()", ctx);
  assert.equal(bar.frame(.4, 0).shown, .4);
  const ahead = bar.frame(.7, .05);
  assert.ok(ahead.shown > .4 && ahead.shown < .7);
  bar.frame(.7, .25);
  assert.ok(bar.frame(.7, .9).turn > 0);
  assert.equal(ctx.barAngle(.5), Math.PI);
  assert.equal(bar.frame(.2, 2.2).shown, .2);
  bar.frame(.8, 2.5);
  assert.equal(bar.frame(.8, 3).turn, 0);
  const still = vm.runInContext("new BarFlight()", ctx);
  still.frame(0, 0);
  assert.equal(still.frame(.8, .01, true).shown, .8);
  assert.equal(still.frame(.9, .3).turn, 0);
});

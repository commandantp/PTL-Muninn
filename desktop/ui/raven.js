"use strict";

// The airborne silhouette from Raven.swift. Use the same clock across progress redraws.
const flight = "M 512.0 406.3 C 507.0 417.5, 502.1 432.9, 498.4 451.1 C 487.2 458.1, 479.8 470.7, 479.8 486.1 C 479.8 502.9, 486.0 514.1, 490.9 523.9 C 494.6 542.1, 493.4 567.3, 490.9 588.3 C 461.2 553.3, 425.2 502.9, 399.2 452.5 C 383.8 424.6, 359.9 418.6, 363.0 413.5 C 355.6 425.7, 371.5 455.4, 381.4 473.3 C 360.7 435.9, 335.5 427.4, 338.6 422.4 C 331.3 434.6, 350.4 470.3, 360.3 488.1 C 343.2 457.2, 320.3 453.0, 323.5 448.0 C 316.1 460.1, 326.1 479.2, 335.9 497.0 C 380.6 563.1, 430.2 626.1, 486.0 673.7 C 487.2 689.1, 486.0 703.1, 484.7 717.1 C 478.5 738.1, 471.1 760.5, 464.9 784.3 L 512.0 813.7 L 559.1 784.3 C 552.9 760.5, 545.5 738.1, 539.3 717.1 C 538.0 703.1, 536.8 689.1, 538.0 673.7 C 593.8 626.1, 643.4 563.1, 688.1 497.0 C 697.9 479.2, 707.9 460.1, 700.5 448.0 C 703.7 453.0, 680.8 457.2, 663.7 488.1 C 673.6 470.3, 692.7 434.6, 685.4 422.4 C 688.5 427.4, 663.3 435.9, 642.6 473.3 C 652.5 455.4, 668.4 425.7, 661.0 413.5 C 664.1 418.6, 640.2 424.6, 624.8 452.5 C 598.8 502.9, 562.8 553.3, 533.1 588.3 C 530.6 567.3, 529.4 542.1, 533.1 523.9 C 538.0 514.1, 544.2 502.9, 544.2 486.1 C 544.2 470.7, 536.8 458.1, 525.6 451.1 C 521.9 432.9, 517.0 417.5, 512.0 406.3 Z";

// Rotate the outline's control points at the shoulder, as Raven.moved does.
// Delay the feather tips slightly, leaving head, body and tail untouched.
function sweptOutline(sweep, tips) {
  function ease(t) {
    const v = Math.max(0, Math.min(1, t));
    return v * v * (3 - 2 * v);
  }
  return flight.replace(/([\d.]+) ([\d.]+)/g, (pair, px, py) => {
    const x = Number(px), y = Number(py), reach = Math.abs(x - 512);
    if (reach <= 40 || y >= 700) return pair;
    const flap = sweep + (tips - sweep) * ease((reach - 45) / 140);
    const side = Math.sign(x - 512), pivot = 512 + side * 22;
    const angle = side * flap * ease((reach - 40) / 35) * 1.15;
    const c = Math.cos(angle), s = Math.sin(angle), dx = x - pivot, dy = y - 632;
    return (pivot + dx * c - dy * s).toFixed(2) + " " + (632 + dx * s + dy * c).toFixed(2);
  });
}

let wingFrames;
function beatWings(path, elapsed) {
  const phase = t => .35 + .77 * Math.sin(t * Math.PI) ** 2;
  wingFrames ||= Array.from({ length: 17 }, (_, i) => {
    const pathData = sweptOutline(phase(i / 16), phase(i / 16 - .1));
    return { d: 'path("' + pathData + '")' };
  });
  path.animate(wingFrames, { duration: 500, iterations: Infinity, delay: -elapsed * 1000 });
}

// BarFlight and BarPicture from Raven.swift. Keep the clock across DOM redraws.
// Follow a slow card more loosely, but never get ahead of the engine.
class BarFlight {
  speed = 0;
  between = .08;
  frame(target, now, still = false) {
    if (still || this.seen == null) {
      this.shown = this.said = target;
      this.speed = 0;
      this.saidAt = null;
      if (target >= .5) this.looped = true;
    } else {
      if (target !== this.said) {
        if (target > this.said && this.saidAt != null)
          this.between += (Math.min(.45, Math.max(.02, now - this.saidAt)) - this.between) * .25;
        this.said = target;
        this.saidAt = now;
      }
      const was = this.shown, dt = Math.min(.25, Math.max(0, now - this.seen));
      const follow = Math.min(20, Math.max(5, 1.7 / this.between));
      const gap = was - target, pull = this.speed + follow * gap, fade = Math.exp(-follow * dt);
      this.shown = target + (gap + pull * dt) * fade;
      this.speed = Math.max(0, (this.speed - follow * pull * dt) * fade);
      if (target <= was || this.shown >= target - 1e-6) {
        this.shown = target;
        this.speed = 0;
      }
      if (!this.looped && was < .5 && this.shown >= .5) {
        this.looped = true;
        if (target < 1) this.loopStart = now;
      }
    }
    this.seen = now;
    const turn = this.loopStart == null || still ? 0 : (now - this.loopStart) / 1.8;
    return { shown: this.shown, turn: turn >= 1 ? 0 : turn };
  }
}

function barAngle(u) {
  const gathered = x => x ** 3 - x ** 4 / 2;
  const arc = u < .3 ? .3 * gathered(u / .3) : u > .7 ? .7 - .3 * gathered((1 - u) / .3) : u - .15;
  return arc / .7 * 2 * Math.PI;
}

let barFlight, barTick;
function followBar(bar, perch) {
  const fill = bar.firstChild, target = parseFloat(fill.style.width) / 100;
  bar.setAttribute("aria-valuenow", Math.floor(target * 100));
  barFlight ??= new BarFlight();
  function draw() {
    const still = reduced.matches || document.hidden;
    const { shown, turn } = barFlight.frame(target, performance.now() / 1000, still);
    const angle = barAngle(turn), x = 16 * Math.sin(angle), y = 14 * (Math.cos(angle) - 1);
    const heading = Math.PI / 2 - Math.atan2(14 * Math.sin(angle), 16 * Math.cos(angle));
    fill.style.width = shown * 100 + "%";
    perch.style.left = "min(100%, calc(" + fill.style.width + " + 12px))";
    perch.style.transform = "translate(" + x + "px," + y + "px) rotate(" + heading + "rad)";
    if (!still && (shown !== target || barFlight.loopStart + 1.8 > barFlight.seen))
      barTick = requestAnimationFrame(draw);
  }
  draw();
}

let ravenSince = 0;
function placeRaven(main) {
  if (barTick != null) cancelAnimationFrame(barTick);
  if (drawn !== S.screen) resetRaven();
  if (reduced.matches) ravenEjected = ravenNod = false;
  const mark = main.querySelector(".mark");
  const bar = ["running", "comparing"].includes(S.screen) && main.querySelector(".meter:not(.wait)");
  const orbit = S.screen === "reading";
  if (!bar) barFlight = null;
  if (!bar && (!mark || !(orbit || ["home", "card", "done"].includes(S.screen)))) return;
  if (drawn !== S.screen || (bar && !barFlight)) ravenSince = performance.now();
  const elapsed = (performance.now() - ravenSince) / 1000;
  const bird = icon("card");
  bird.setAttribute("class", "raven");
  if (orbit || bar) {
    bird.setAttribute("viewBox", "300 400 424 424");
    bird.firstChild.setAttribute("d", flight);
    if (!reduced.matches) beatWings(bird.firstChild, elapsed);
  } else bird.setAttribute("viewBox", "-282 -190 540 348");     // its feet in the middle, 10 above the bottom
  const perch = h(".perch", { class: bar ? "along" : orbit ? "orbit" : "rest" }, bird);
  if (bar) {
    bar.classList.add("flying");
    followBar(bar, perch);
    bar.append(perch);
  } else {
    mark.classList.add("stage");
    if (drawn !== S.screen && drawn === "running" && S.screen === "done" &&
        S.safe?.safe && S.safe.copies === 2 && !S.result.failed && S.result.done > 0 &&
        !document.hidden && !reduced.matches) duet = visitHuginn();
    if (!orbit) {
      const pair = duet && S.safe?.safe;
      rig.paint(bird, restPose(pair ? { look: .45 } : asleep ? dozing(1) : {}));
      if (pair) {
        const other = bird.cloneNode(true);
        other.classList.add("companion");
        perch.append(other);
      }
    }
    mark.append(perch);
    if (!orbit && !reduced.matches) onPerch(perch, bird);
  }
  for (const part of [perch, ...perch.children]) part.style.animationDelay = "-" + elapsed + "s";
}

// Play is local to a visit. No animation delays the next engine request.
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let ravenEjected = false, ravenNod = false, duet = false;
let offset = 0, direction = 0, lastHop = 0, looks = 0;
let idleTimer, returnTimer, glanceTimer, restingUntil = 0, asleep = false;
const restingBird = () => document.querySelector(".rest .raven");
reduced.addEventListener("change", () => {
  resetRaven();
  ravenEjected = ravenNod = false;
  drawn = "";
  render();
});
const between = (a, b) => 1000 * (a + Math.random() * (b - a));

function visitHuginn() {
  const last = Number(store.get("raven.huginn.last"));
  const visit = !last || (Date.now() - last >= 3600000 &&
    store.get("raven.huginn.previous") !== "yes" && Math.random() < .08);
  store.set("raven.huginn.previous", visit ? "yes" : "no");
  if (visit) store.set("raven.huginn.last", String(Date.now()));
  return visit;
}

function resetRaven() {
  clearTimeout(idleTimer);
  clearTimeout(returnTimer);
  clearTimeout(glanceTimer);
  offset = direction = looks = lastHop = restingUntil = 0;
  asleep = duet = false;
  watch = {};
}

// Standing, the bird is painted by the rig: only its head moves, or its feathers, as on the Mac.
const restPose = changes => rig.perched({ ...watch, ...changes });
let watch = {}, act = 0;
function perform(bird, seconds, poseAt) {
  const since = performance.now(), mine = ++act;
  (function draw() {
    if (mine !== act) return;
    if (!bird.isConnected) { act = 0; return; }          // the screen was drawn again, with a bird at rest
    const u = Math.min(1, (performance.now() - since) / 1000 / seconds);
    rig.paint(bird, restPose(poseAt(u)));
    if (u < 1) requestAnimationFrame(draw);
    else act = 0;
  })();
}

// It looks down, a small nod, and back at you with a blink.
function nod(bird, duration = 750) {
  if (!bird || reduced.matches || asleep || act || bird.getAnimations().length) return;
  const seconds = duration / 1000, e = (u, from, length) => rig.ease((u - from) / length);
  perform(bird, seconds, u => {
    const down = e(u, 0, .22) * (1 - e(u, .66, .3)), bob = Math.sin(Math.PI * e(u, .22, .4));
    return { look: 1 - .5 * down, tilt: -.3 * down - .18 * bob, dip: 3 * bob,
      blink: 1 - .9 * Math.sin(Math.PI * e(u, .6, .2)) };
  });
}

// PerchMoments.doze, from awake (0) to asleep (1): the head goes under the wing.
let drowsy = 0;
function dozing(u) {
  drowsy = u;
  const t = 3.9 * u, e = (from, length) => rig.ease((t - from) / length);
  return { gaze: 0, tilt: 0, look: 1 - .75 * e(0, .35) * (1 - e(.7, .35)), tuck: e(2.1, 1), dip: 6 * e(2.4, .8),
    fluff: .9 * Math.sin(Math.PI * e(1.5, .45)) + .4 * e(1.75, .2),
    blink: (1 - .9 * Math.sin(Math.PI * e(1.15, .45))) * (1 - e(2.3, .45)) };
}

function idle() {
  if (S.screen !== "home" || reduced.matches) return;
  const bird = restingBird();
  if (!bird) return;
  clearTimeout(idleTimer);
  if (asleep) {
    asleep = false;
    const from = dozing(drowsy);
    perform(bird, .4, u => {
      const k = 1 - rig.ease(u);
      return { look: 1 - (1 - from.look) * k, tuck: from.tuck * k, fluff: from.fluff * k, dip: from.dip * k,
        blink: 1 - (1 - from.blink) * k };
    });
  }
  idleTimer = setTimeout(() => {
    if (reduced.matches || !restingBird()) return;
    asleep = true;
    perform(restingBird(), 3.9, dozing);
  }, document.querySelector(".stage .sd") ? between(60, 90) : between(100, 160));
}

function glanceLater() {
  if (S.screen === "card" && looks >= 3) return;
  const inbox = S.screen === "home";
  const wait = inbox ? (looks ? between(45, 90) : between(20, 40)) :
    looks ? between(40, 70) : cardHasNew() ? between(25, 45) : between(1.2, 2.4);
  glanceTimer = setTimeout(() => {
    if (reduced.matches || !restingBird()) return;
    nod(restingBird(), between(1.1, 1.7));
    looks++;
    glanceLater();
  }, wait);
}

function feather(perch) {
  if (Math.random() >= .05) return;
  const plume = h("span.feather", { "aria-hidden": "true" });
  perch.append(plume);
  plume.animate({ transform: ["translate(0,0)", "translate(-18px,12px) rotate(65deg)",
    "translate(8px,26px)", "translate(-12px,50px) rotate(80deg)"], opacity: [1, 1, .7, 0] },
    between(2.3, 2.9)).onfinish = () => plume.remove();
}

function hop(bird, next) {
  const from = offset, loop = Math.abs(next) > 10;
  offset = loop ? -Math.sign(next) * 9 : next;
  if (loop) feather(bird.parentNode);
  const x = offset - from, sign = Math.sign(next);
  const points = loop ? [[0, 0], [42 * sign, 22], [0, 69], [-55 * sign, 32], [x, 0]] :
    [[0, 0], [0, 2], [x / 2, -9], [x, 1], [x, 0]];
  bird.style.left = offset + "px";
  bird.animate(points.map(([dx, dy]) => ({ translate: (dx - x) + "px " + dy + "px" })),
    { duration: loop ? 3600 : 470, easing: "ease-in-out" });
}

function onPerch(perch, bird) {
  bird.style.left = offset + "px";
  if (ravenNod) { ravenNod = false; nod(bird); }
  if (drawn !== S.screen && ["home", "card"].includes(S.screen)) {
    idle();
    glanceLater();
  }
  if (ravenEjected && S.screen === "home") {
    ravenEjected = false;
    restingUntil = performance.now() + 5000;
    feather(perch);
  }
  const remaining = restingUntil - performance.now();
  if (remaining > 0) {
    const logo = document.querySelector(".logo img").getBoundingClientRect();
    const here = perch.getBoundingClientRect();
    const home = (logo.x - here.x) + "px " + (logo.y - here.y) + "px";
    bird.animate([{ translate: "0px 0px" }, { translate: home, opacity: 0, offset: .32 },
      { translate: home, opacity: 0, offset: .68 }, { translate: "0px 0px" }],
      { duration: 5000, delay: remaining - 5000, easing: "ease-in-out" });
  }
  if (duet) return;
  bird.addEventListener("click", e => {
    if (reduced.matches || bird.getAnimations().some(a => !(a instanceof CSSTransition))) return;
    if (asleep) return idle();
    const now = performance.now();
    if (now - lastHop > 3500 || !direction)
      direction = e.clientX < bird.getBoundingClientRect().left + 10 ? 1 : -1;
    lastHop = now;
    hop(bird, offset + direction * (4 + Math.random() * 5));
    clearTimeout(returnTimer);
    returnTimer = setTimeout(() => {
      if (restingBird() && !reduced.matches && !asleep) hop(restingBird(), 0);
    }, between(25, 40));
  });
}

addEventListener("pointermove", e => {
  const bird = restingBird();
  if (!bird || reduced.matches || duet) return;
  idle();
  // Its head follows the mouse, as RavenStage does, and turns back to you once the mouse is gone.
  const box = bird.getBoundingClientRect(), part = (from, length, v) => Math.min(1, Math.max(0, (v - from) / length));
  const x = e.clientX - box.left - box.width * .38, y = e.clientY - box.top - box.height * .19;
  lookToward({ look: 1 - .62 * part(6, 64, -x), gaze: -part(6, 50, x), tilt: .12 * part(6, 50, x) - .08 * part(18, 40, -y) });
});
addEventListener("pointerout", e => { if (!e.relatedTarget && restingBird()) lookToward({ look: 1, gaze: 0, tilt: 0 }); });

let toward, seenAt = null;
function lookToward(target) {
  toward = target;
  if (seenAt !== null) return;
  seenAt = performance.now();
  requestAnimationFrame(follow);
}
function follow() {
  const bird = restingBird(), now = performance.now(), k = 1 - Math.exp((seenAt - now) / 90);
  if (!bird || asleep || duet) { seenAt = null; return; }
  let left = 0;
  for (const key of ["look", "gaze", "tilt"]) {
    const from = watch[key] ?? (key === "look" ? 1 : 0);
    watch[key] = from + (toward[key] - from) * k;
    left += Math.abs(toward[key] - watch[key]);
  }
  if (!act) rig.paint(bird, restPose({}));
  seenAt = left > .002 ? now : null;
  if (seenAt !== null) requestAnimationFrame(follow);
}

addEventListener("click", e => {
  if (!e.target.matches(".logo img") || reduced.matches ||
      ["reading", "running", "comparing"].includes(S.screen)) return;
  const bird = restingBird();
  if (bird && restingUntil > performance.now()) {
    restingUntil = 0;
    bird.getAnimations().forEach(a => a.finish());
  } else if (bird) nod(bird, 1250);
  else e.target.animate({ translate: ["0 0", "0 -5px", "0 0", "0 -3px", "0 0"],
    filter: ["none", "drop-shadow(0 0 7px #f1b26a)", "none"] }, 1150);
});

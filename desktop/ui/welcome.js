"use strict";

// Coordinates and timing from WelcomeStage and RavenPose in WelcomeRaven.swift.
function welcomePose(time) {
  const t = time >= 6.7 ? 0 : time;
  function e(start, length) {
    const u = Math.max(0, Math.min(1, (t - start) / length));
    return u * u * (3 - 2 * u);
  }
  const u = e(.67, 1.86) - e(4.33, 1.53), v = 1 - u;
  const x = 66 * v * v + 399.5 * u * v + 333.5 * u * u;
  const y = 84.8 * v * v - 107.52 * u * v + 27.3 * u * u;
  const bend = Math.atan2(267.5, 277.12 * v - 162.12 * u);
  const heading = bend * e(.61, .35) * (1 - e(1.84, .36)) +
    (bend - Math.PI) * e(4.29, .45) * (1 - e(5.41, .45));
  const flying = e(.5, .28) - e(2.08, .31) + e(4.25, .29) - e(5.47, .37);
  const beat = .35 + .77 * Math.sin((t - .57) * 9.3 + .35 * Math.sin(5 * t)) ** 2;
  const glide = e(1.17, .23) - e(1.6, .19) + e(4.74, .22) - e(5.18, .21);
  return {
    u, x, y, heading, sweep: (beat + (.66 + .04 * Math.sin(7 * t) - beat) * glide) * flying,
    dip: 19 * Math.sin(Math.PI * e(2.52, .27)) + 34 * (e(4.05, .15) - e(4.21, .14)),
    profile: e(2.01, .49) - e(4.29, .4), fold: e(2.46, .38) - e(4.13, .24),
    fan: e(1.95, .3) - e(2.55, .3) + .6 * (e(4.28, .18) - e(4.55, .3)),
    legs: e(2.3, .2) - e(4.36, .16), perched: (t >= 2.53) - e(4.33, .08),
    look: e(3.04, .27) - e(3.94, .21), gaze: e(3.9, .16) - e(4.4, .2), flying,
    tilt: .31 * (e(3.37, .18) - e(3.82, .17)) - .12 * Math.sin(Math.PI * e(2.7, .32)),
    blink: 1 - .92 * Math.sin(Math.PI * e(3.61, .15)),
    glow: e(0, .32) - e(.35, .43) + e(5.56, .38) - e(6, .64),
    warm: e(2.48, .24) - e(6, .7), ripple: e(2.49, .64),
    dim: e(2.24, .34) - e(4.24, .38),
  };
}

function welcomeFilm() {
  const canvas = h("canvas.welcomeFilm", { width: 840, height: 376, "aria-hidden": "true" });
  const ctx = canvas.getContext("2d"), amber = "#f1b26a", green = "#6ccb8e", bg = "#061a22";
  // The amber, turned `k` of the way to the darker feather.
  const beak = k => "rgb(" + [[241, 197], [178, 130], [106, 62]].map(([a, b]) => Math.round(a + (b - a) * k)) + ")";
  const colors = { body: amber, feather: "#c5823e", eye: bg, gap: bg, beak };
  const card = new Path2D("M32 16H88L107 35V119Q107 126 100 126H32Q25 126 25 119V23Q25 16 32 16Z");
  const way = new Path2D("M66 84.8Q199.75 -53.76 333.5 27.3");
  const drive = new Path2D();
  drive.roundRect(269, 48, 126, 78, 13);
  function circle(x, y, r, color) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = color;
    ctx.fill();
  }
  function draw(time) {
    const p = welcomePose(time);
    ctx.setTransform(2, 0, 0, 2, 0, 120);
    ctx.clearRect(0, -60, 420, 188);
    ctx.save();
    ctx.lineCap = "round";
    ctx.setLineDash([1, 7]);
    ctx.lineWidth = 1.5;
    ctx.globalAlpha = 1 - .82 * p.dim;
    ctx.strokeStyle = "#27505a";
    ctx.stroke(way);
    ctx.beginPath();
    ctx.rect(0, -60, p.x, 188);
    ctx.clip();
    ctx.strokeStyle = amber;
    ctx.globalAlpha *= .7;
    ctx.stroke(way);
    ctx.restore();

    ctx.save();
    ctx.lineWidth = 3;
    ctx.strokeStyle = amber;
    ctx.shadowColor = amber;
    ctx.shadowBlur = 20 * p.glow;
    ctx.stroke(card);
    ctx.fillStyle = amber;
    for (let i = 0; i < 8; i++) {
      ctx.beginPath();
      ctx.roundRect(32 + 7.5 * i, 24, 4, 12, 2);
      ctx.fill();
    }
    ctx.restore();
    ctx.save();
    ctx.lineWidth = 3.5;
    ctx.strokeStyle = "#94bbbf";
    ctx.stroke(drive);
    ctx.fillStyle = "#94bbbf";
    ctx.fillRect(283, 102, 98, 2.5);
    circle(374, 115, 5, "#94bbbf");
    ctx.globalAlpha = p.warm;
    ctx.strokeStyle = amber;
    ctx.stroke(drive);
    ctx.fillStyle = amber;
    ctx.fillRect(283, 102, 98, 2.5);
    circle(374, 115, 5, green);
    ctx.globalAlpha = .85 * Math.sin(Math.PI * p.ripple);
    ctx.strokeStyle = green;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(374, 115, 5 + 22 * p.ripple, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    ctx.save();
    const unit = .1414 * (1 + .1 * Math.sin(Math.PI * p.u)), dt = 1 / 60;
    const turning = (welcomePose(time + dt).heading - welcomePose(Math.max(0, time - dt)).heading) / dt / 2;
    ctx.translate(p.x, p.y + p.dip * .1414);
    ctx.rotate(p.heading);
    ctx.shadowColor = amber;
    ctx.shadowBlur = 20 * p.glow;
    ctx.scale(unit, unit);
    rig.draw(ctx, rig.pose({ ...p, travel: p.u, sweepTips: welcomePose(Math.max(0, time - .05)).sweep,
      bank: Math.max(-.18, Math.min(.18, .1 * turning)) * p.flying }), colors);
    ctx.restore();
  }

  let elapsed = 0, previous = null, frame, timer;
  function tick(now) {
    if (!canvas.isConnected) return;
    if (previous !== null) elapsed = (elapsed + (now - previous) / 1000) % 10;
    previous = now;
    draw(elapsed);
    if (elapsed < 6.7) frame = requestAnimationFrame(tick);
    else timer = setTimeout(() => { frame = requestAnimationFrame(tick); }, (10 - elapsed) * 1000);
  }
  function pause() {
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    previous = null;
  }
  function resume() {
    pause();
    if (reduced.matches) draw(1.38);
    else if (!document.hidden && document.hasFocus()) frame = requestAnimationFrame(tick);
  }
  const listeners = new AbortController();
  const options = { signal: listeners.signal };
  addEventListener("blur", pause, options);
  addEventListener("focus", resume, options);
  document.addEventListener("visibilitychange", resume, options);
  canvas.stop = () => { pause(); listeners.abort(); };
  draw(0);
  resume();
  return canvas;
}

function welcomePage() {
  const start = button("start", t("welcome.start"), finishWelcome, { main: true });
  start.autofocus = true;
  return h(".page.intro", {}, welcomeFilm(),
    h("h1", {}, h("img", { src: "wordmark.png", alt: "PTL Muninn" })),
    h(".tagline", {}, t("welcome.tagline")),
    h(".benefits", {}, [["import", "download"], ["rename", "calendar"], ["protect", "shieldOk"]].map(([key, sign]) =>
      h(".panel", {}, icon(sign), h("b", {}, t("welcome." + key + ".title")), h(".sub", {}, t("welcome." + key + ".detail"))))),
    actions(start));
}

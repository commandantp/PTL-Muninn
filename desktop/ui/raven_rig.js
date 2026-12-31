"use strict";

// The raven of the Mac app, part by part: a port of RavenRig and RavenPose in
// WelcomeRaven.swift, with the same names and numbers. Change both together.
// Points are [x, y] in the units of the 1024 drawing, (0, 0) at the middle of the rune, y down.
// An outline is its first point, then two controls and an end for each curve.
// Seen from above (profile 0) the parts are the rune, cut along its landmarks. Seen from
// the side (profile 1) the bird stands. Each part has as many points in both.
const rig = (() => {
  const { PI, cos, sin, min, max, abs, hypot } = Math;
  const ease = x => { const u = min(max(x, 0), 1); return u * u * (3 - 2 * u); };
  const mix = (a, b, k) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k];
  const straight = (a, b) => [mix(a, b, 1 / 3), mix(a, b, 2 / 3), b];
  const direction = (from, to) => Math.atan2(to[1] - from[1], to[0] - from[0]);

  /* ---- seen from above: the logo ---- */

  const steps = flight.match(/[MCL][^MCLZ]+/g).map(step => {
    const n = step.match(/[\d.]+/g).map(Number);
    return n.flatMap((x, i) => i % 2 ? [] : [[x - 512, n[i + 1] - 610]]);
  });
  const end = i => steps[i].at(-1);
  const curve = i => steps[i].length === 3 ? steps[i] : straight(end(i - 1), end(i));
  const curves = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => curve(from + i)).flat();
  const seam = (a, b, dx, dy) => [[a[0] + dx, a[1] + dy], [b[0] + dx, b[1] + dy], b];
  const topHead = [end(0), ...curves(1, 3), ...seam(end(3), end(27), 0, 30), ...curves(28, 30)];
  const topBody = [end(3), ...curve(4), ...straight(end(4), end(12)), ...curve(13), ...seam(end(13), end(17), 0, 25),
    ...curve(18), ...straight(end(18), end(26)), ...curve(27), ...seam(end(27), end(3), 0, -25)];
  const topTail = [end(13), ...curves(14, 17), ...seam(end(17), end(13), 0, -25)];
  const topFarWing = [end(4), ...curves(5, 12), ...seam(end(12), end(4), 20, 0)];
  const topNearWing = [end(18), ...curves(19, 26), ...seam(end(26), end(18), -20, 0)];

  /* ---- seen from the side, standing ---- */

  function ellipse([x, y], a, b, tilt, angles) {
    const ct = cos(tilt * PI / 180), st = sin(tilt * PI / 180);
    const place = (u, v) => [x + a * u * ct - b * v * st, y + a * u * st + b * v * ct];
    return angles.slice(1).reduce((out, to, i) => {
      const t0 = angles[i] * PI / 180, t1 = to * PI / 180, k = 4 / 3 * Math.tan((t1 - t0) / 4);
      return [...out, place(cos(t0) - k * sin(t0), sin(t0) + k * cos(t0)),
        place(cos(t1) + k * sin(t1), sin(t1) - k * cos(t1)), place(cos(t1), sin(t1))];
    }, [place(cos(angles[0] * PI / 180), sin(angles[0] * PI / 180))]);
  }
  const sideBody = ellipse([10, 10], 112, 72, 36, [160, 125, 85, 40, -35, -80, -125, -160, -200]);
  const sideHead = [[-242, -102], [-220, -98], [-184, -104], [-150, -104], [-142, -92], [-134, -76], [-124, -64],
    [-112, -46], [-98, -32], [-80, -24], [-60, -18], [-30, -40], [-24, -70], [-22, -96], [-30, -122], [-46, -146],
    [-62, -172], [-112, -184], [-150, -156], [-186, -152], [-222, -130], [-242, -102]];
  const sideTail = [[60, 90], [120, 104], [184, 118], [236, 122], ...straight([236, 122], [256, 110]),
    ...straight([256, 110], [240, 96]), [196, 84], [140, 58], [100, 30], [82, 46], [70, 70], [60, 90]];
  const feetDepth = 148, feetMiddle = -12, feet = [[-30, feetDepth], [6, feetDepth]];
  const skull = [-96, -128], skullRadius = 54, eyeRadius = 11, eye = { x: -30, y: -8, depth: 38 };
  const settle = [6, 14], gapWidth = 16;

  // The beak is a solid, cut into slices from its base to its tip.
  const beakSlices = (() => {
    const sampled = q => Array.from({ length: 241 }, (_, i) => {
      const t = i / 240, u = 1 - t, k = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
      return [0, 1].map(axis => k.reduce((sum, w, j) => sum + w * q[j][axis], 0));
    });
    const culmen = sampled(sideHead.slice(18, 22)), mandible = sampled(sideHead.slice(0, 4));
    const height = (line, x) => {
      const i = line.findIndex((p, j) => j + 1 < line.length && p[0] !== line[j + 1][0] && (p[0] - x) * (line[j + 1][0] - x) <= 0);
      if (i < 0) return (abs(line[0][0] - x) < abs(line.at(-1)[0] - x) ? line[0] : line.at(-1))[1];
      return line[i][1] + (line[i + 1][1] - line[i][1]) * (x - line[i][0]) / (line[i + 1][0] - line[i][0]);
    };
    return Array.from({ length: 40 }, (_, k) => {
      const s = k / 39, x = sideHead[3][0] + (sideHead[0][0] - sideHead[3][0]) * s;
      return { x, top: height(culmen, x), bottom: height(mandible, x), width: 23 * (1 - s) ** .7 };
    });
  })();
  const beakSection = [[0, 0], ...[.005, .02, .05, .1, .2, .35, .5, .65, .8, 1].flatMap(t => {
    const width = t <= .2 ? (t / .2) ** .4 : 1 - .62 * ((t - .2) / .8) ** 1.5;
    return [[width, t], [-width, t]];
  })];

  // The neck: the throat's top, two controls, the chest; the back, two controls, the nape's top.
  const back = [1.4, -73.3], backControl = [back[0] - 18 * .96, back[1] - 18 * .27];
  const neckPlain = [...sideHead.slice(6, 10), ...sideHead.slice(12, 16)];
  const neckProfile = [sideHead[6], sideHead[7], [-88.5 - 15 * .2, -10.5 - 15 * .98], [-88.5, -10.5],
    back, backControl, sideHead[14], sideHead[15]];
  const neckFront = (() => {
    const onSkull = a => [skull[0] + skullRadius * cos(a * PI / 180), skull[1] + skullRadius * sin(a * PI / 180)];
    const throat = onSkull(160), nape = onSkull(-20);
    return [throat, [throat[0] + 11.9, throat[1] + 32.9], [-80.6 - 35 * .43, 12.3 - 35 * .9], [-80.6, 12.3],
      back, backControl, [nape[0] + 6.8, nape[1] + 18.8], nape];
  })();

  /* ---- the joints ---- */

  const NECK = 0, NEAR = 1, FAR = 2, RUMP = 3, HIPS = 4;
  const topMiddle = [0, 0], sideMiddle = [10, 10];
  const topJoints = [[0, -90], [22, 22], [-22, 22], [0, 100], [-8, 40], [8, 40]];
  const sideJoints = [[-70, -50], [-4, -54], [-16, -60], [98, 52], [-26, 62], [2, 66]];
  function turn(p, a, q, b) {
    const d = direction(b, q) - direction(a, p);
    return d > PI ? d - 2 * PI : d < -PI ? d + 2 * PI : d;
  }
  const bodyTurn = turn(topJoints[NECK], topMiddle, sideJoints[NECK], sideMiddle);
  const headTurn = turn(end(0), topJoints[NECK], sideHead[0], sideJoints[NECK]);
  const tailTurn = turn(end(15), topJoints[RUMP], [256, 110], sideJoints[RUMP]);
  const nearWing = { shoulder: topJoints[NEAR], along: direction(topJoints[NEAR], end(22)),
    raised: -56 * PI / 180, raisedSize: 1, folded: 30 * PI / 180, foldedLength: .95, foldedWidth: .78 };
  const farWing = { shoulder: topJoints[FAR], along: direction(topJoints[FAR], end(8)),
    raised: -66 * PI / 180, raisedSize: .9, folded: 26 * PI / 180, foldedLength: .88, foldedWidth: .6 };
  // The one darker feather of the folded near wing.
  const accent = [[20, 40], [90, 50], [180, 40], [236, 22], [180, 52], [90, 66], [20, 48]].map(([a, c]) => {
    const ux = cos(nearWing.along), uy = sin(nearWing.along);
    return [nearWing.shoulder[0] + a * ux - c * uy, nearWing.shoulder[1] + a * uy + c * ux];
  });

  // `top` becomes `side` point by point while the part turns round its joint.
  function blend(top, a, side, b, turned, w, pivot) {
    if (w <= 0) return top.map(p => [pivot[0] + p[0] - a[0], pivot[1] + p[1] - a[1]]);
    if (w >= 1) return side.map(p => [pivot[0] + p[0] - b[0], pivot[1] + p[1] - b[1]]);
    const cb = cos(-turned), sb = sin(-turned), cw = cos(turned * w), sw = sin(turned * w);
    return top.map((p, i) => {
      const tx = p[0] - a[0], ty = p[1] - a[1], qx = side[i][0] - b[0], qy = side[i][1] - b[1];
      const mx = tx + (qx * cb - qy * sb - tx) * w, my = ty + (qx * sb + qy * cb - ty) * w;
      return [pivot[0] + mx * cw - my * sw, pivot[1] + mx * sw + my * cw];
    });
  }

  // Raven.moved: a wing turns round its shoulder, the tip more than the root.
  function moved([x, y], flap) {
    const reach = abs(x);
    if (!flap || reach <= 40 || y >= 90) return [x, y];
    const side = x < 0 ? -1 : 1, angle = side * flap * ease((reach - 40) / 35) * 1.15;
    const dx = x - side * 22, dy = y - 22;
    return [side * 22 + dx * cos(angle) - dy * sin(angle), 22 + dx * sin(angle) + dy * cos(angle)];
  }

  function wing(outline, w, pose, shoulder) {
    const lift = ease(pose.profile / .7), raise = (w.raised - w.along) * lift, axis = w.along + raise;
    const size = 1 + (w.raisedSize - 1) * lift, ux = cos(axis), uy = sin(axis), cr = cos(raise), sr = sin(raise);
    const along = 1 + (w.foldedLength - 1) * pose.fold, across = 1 + (w.foldedWidth - 1) * pose.fold;
    const lay = (w.folded - w.raised) * pose.fold, cl = cos(lay), sl = sin(lay);
    return outline.map(p => {
      const tip = ease((abs(p[0]) - 45) / 140);
      const swept = moved(p, pose.sweep + (pose.sweepTips - pose.sweep) * tip);
      const x = swept[0] * (1 + pose.bank * tip * (p[0] < 0 ? 1 : -1)) - w.shoulder[0], y = swept[1] - w.shoulder[1];
      const rx = size * (x * cr - y * sr), ry = size * (x * sr + y * cr);
      const a = (rx * ux + ry * uy) * along, c = (ry * ux - rx * uy) * across;
      const fx = a * ux - c * uy, fy = a * uy + c * ux;
      return [shoulder[0] + fx * cl - fy * sl, shoulder[1] + fx * sl + fy * cl];
    });
  }
  const fanned = (outline, fan) => outline.map(([x, y]) => [x * (1 + .6 * fan * ease((y - 100) / 100)), y]);
  function lifted(outline, pose) {
    const r = sideJoints[RUMP], axis = direction(r, [256, 110]), ux = cos(axis), uy = sin(axis);
    const cu = cos(-.006 * pose.dip), su = sin(-.006 * pose.dip);
    return outline.map(p => {
      const x = p[0] - r[0], y = p[1] - r[1], a = x * ux + y * uy;
      const c = (y * ux - x * uy) * (1 + .45 * pose.fan * min(max(a / 150, 0), 1));
      const px = a * ux - c * uy, py = a * uy + c * ux;
      return [r[0] + px * cu - py * su, r[1] + px * su + py * cu];
    });
  }

  // The smallest outline that holds all the points.
  function hull(points) {
    const sorted = points.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const half = list => {
      const out = [];
      for (const p of list) {
        while (out.length > 1 && cross(out.at(-2), out.at(-1), p) <= 0) out.pop();
        out.push(p);
      }
      return out.slice(0, -1);
    };
    return [...half(sorted), ...half([...sorted].reverse())];
  }

  /* ---- the head, turned `look` of the way toward you ---- */

  function headOf(pose) {
    const { look, tilt, tuck } = pose, r = skullRadius;
    const cy = cos(look * PI / 2), sy = sin(look * PI / 2), ct = cos(tilt), st = sin(tilt);
    const down = [settle[0] * look, settle[1] * look], beakCos = max(cy, 0) ** .6, grown = ease(look / .4);
    const headness = y => 1 - ease((y - skull[1] - .2 * r) / (.9 * r));
    const shorter = x => cy + (beakCos - cy) * ease((-x - .8 * r) / (.8 * r));
    function turned(p, depth = 0, whole = false) {
      const y = p[1] - skull[1], k = whole ? 1 : headness(p[1]), flat = p[0] - skull[0];
      const x = flat + (flat * shorter(flat) + depth * sy - flat) * k;
      const ck = whole ? ct : cos(tilt * k), sk = whole ? st : sin(tilt * k);
      return [skull[0] + x * ck - y * sk + down[0] * k, skull[1] + x * sk + y * ck + down[1] * k];
    }
    const placed = ([x, y]) => [skull[0] + x * ct - y * st + down[0], skull[1] + x * st + y * ct + down[1]];
    const facing = p => placed([(p[0] - skull[0]) * grown, (p[1] - skull[1]) * grown]);
    // Asleep, the head sinks into the shoulders and tilts, the beak under the near wing.
    const middle = [skull[0] + down[0], skull[1] + down[1]];
    function tucked(p, k = tuck) {
      if (!k) return p;
      const size = 1 - .06 * k, x = (p[0] - middle[0]) * size, y = (p[1] - middle[1]) * size;
      const c = cos(-.5 * k), s = sin(-.5 * k);
      return [middle[0] + x * c - y * s + 66 * k, middle[1] + x * s + y * c + 58 * k];
    }

    const view = { head: sideHead.map(p => turned(p)) };
    view.eyes = [eye.depth, -eye.depth].map(depth => ({
      center: tucked(turned([skull[0] + eye.x - 3 * pose.gaze, skull[1] + eye.y], depth, true)),
      width: min(max((-eye.x * sy + depth * cy) / -eye.x, 0), 1),
    }));
    const standing = ease((pose.fold - .3) / .7);
    if (standing > .001 || look > .001) {
      const side = neckPlain.map((p, i) => mix(p, neckProfile[i], standing));
      const out = p => hypot(p[0] - middle[0], p[1] - middle[1]);
      const napeOut = ease((out(facing(neckFront[7])) - out(turned(side[7]))) / 8 + .5), onBody = ease(look / .6);
      const reach = [1, 1, .5, 0, 0, .5, 1, 1];
      const neck = side.map((p, i) => tucked(i < 2 ? mix(turned(p), facing(neckFront[i]), grown)
        : i > 5 ? mix(turned(p), facing(neckFront[i]), napeOut) : mix(p, neckFront[i], onBody), tuck * reach[i]));
      view.neck = [...neck.slice(0, 4), ...straight(neck[3], neck[4]), ...neck.slice(5), ...straight(neck[7], neck[0])];
    }
    if (look > .001) {
      view.skull = { center: tucked(middle), radius: r * grown * (1 - .06 * tuck) };
      const base = sideHead[3][0], dip = .18 * sy * sy;
      const onBeak = (x, y) => [(x - skull[0]) * shorter(x - skull[0]), y - skull[1] + max(base - x, 0) * dip];
      // The head closes across the base of the beak, which is drawn on its own over it.
      const gape = sideHead[3], brow = sideHead[18], inside = [base - 10, (gape[1] + brow[1]) / 2];
      const closing = [inside, ...straight(inside, gape), brow, ...straight(brow, inside)];
      [0, 1, 2, 3, 18, 19, 20, 21].forEach((at, i) => { view.head[at] = placed(onBeak(...closing[i])); });
      const corners = hull(beakSlices.flatMap(s => {
        const top = onBeak(s.x, s.top), bottom = onBeak(s.x, s.bottom);
        return beakSection.map(([side, low]) => [top[0] + side * s.width * sy, top[1] + low * (bottom[1] - top[1])]);
      })).map(p => tucked(placed(p)));
      view.beak = { corners, shade: .6 * ease((look - .1) / .5) };
    }
    view.head = view.head.map(p => tucked(p));
    return view;
  }

  /* ---- one pose ---- */

  const say = p => p[0].toFixed(1) + " " + p[1].toFixed(1);
  const path = outline => outline.reduce((d, p, i) => d + (i ? i % 3 === 1 ? "C" : " " : "M") + say(p), "") + "Z";
  const oval = (p, rx, ry, tilt = 0) => {
    const dx = rx * cos(tilt), dy = rx * sin(tilt), arc = `A${rx.toFixed(2)} ${ry.toFixed(2)} ${(tilt * 180 / PI).toFixed(1)} 1 1 `;
    return "M" + say([p[0] - dx, p[1] - dy]) + arc + say([p[0] + dx, p[1] + dy]) + arc + say([p[0] - dx, p[1] - dy]) + "Z";
  };

  // The shapes of a pose from back to front, as SVG path data. `color` is body, feather, eye,
  // beak (body turned `shade` of the way to feather) or gap: the thin line of the background
  // that parts the far wing from what stands in front of it.
  function parts(pose) {
    const w = pose.profile, still = ["heading", "sweep", "sweepTips", "profile", "fan", "legs", "dip", "tuck", "fluff"];
    if (still.every(key => !pose[key]) && !pose.travel)
      return [{ color: "body", d: "M" + steps.map(s => (s.length === 3 ? "C" : "L") + s.map(say).join(" ")).join("").slice(1) + "Z" }];

    const middle = mix(topMiddle, sideMiddle, w);
    const body = blend([...topBody, ...topJoints], topMiddle, [...sideBody, ...sideJoints], sideMiddle, bodyTurn, w, middle);
    const joints = body.splice(topBody.length), round = 1 + .07 * pose.fluff;
    const bodyOutline = body.map(p => [middle[0] + (p[0] - middle[0]) * round, middle[1] + (p[1] - middle[1]) * round]);
    const legs = pose.legs > .001 && feet.map((foot, i) => {
      const hip = joints[HIPS + i], from = sideJoints[HIPS + i];
      const toe = mix([hip[0] + (foot[0] - from[0]) * pose.legs, hip[1] + (foot[1] - from[1]) * pose.legs],
        [foot[0], foot[1] - pose.dip], pose.perched);
      return "M" + say(hip) + "L" + say(toe) + "M" + say([toe[0] - 24 * pose.legs, toe[1]]) + "L" + say([toe[0] + 11 * pose.legs, toe[1]]);
    }).join("");
    const tail = blend(fanned(topTail, pose.fan), topJoints[RUMP], lifted(sideTail, pose), sideJoints[RUMP], tailTurn, w, joints[RUMP]);
    const view = headOf(pose);
    const head = blend([...topHead, [-6, -150], [6, -150]], topJoints[NECK],
      [...view.head, ...view.eyes.map(e => e.center)], sideJoints[NECK], headTurn, w, joints[NECK]);
    const eyes = head.splice(topHead.length);

    // One by one: the parts do not all wind the same way.
    const front = [path(tail), path(bodyOutline), path(head)];
    if (view.skull) front.push(oval(view.skull.center, view.skull.radius, view.skull.radius));
    if (view.neck) front.push(path(view.neck));
    const beak = view.beak && { color: "beak", shade: view.beak.shade, d: "M" + view.beak.corners.map(say).join("L") + "Z" };

    const out = [{ color: "body", d: path(wing(topFarWing, farWing, pose, joints[FAR])) }];
    const gap = gapWidth * ease(w / .3);
    if (gap > .05) out.push({ color: "gap", width: gap, d: front.join("") + (beak ? beak.d : "") });
    if (legs) out.push({ color: "body", width: 12, d: legs });
    out.push(...front.map(d => ({ color: "body", d })));
    if (beak && pose.tuck > .5) out.push(beak);
    out.push({ color: "body", d: path(wing(topNearWing, nearWing, pose, joints[NEAR])) });
    if (pose.fold > .001)
      out.push({ color: "feather", opacity: pose.fold, d: path(wing(accent, nearWing, pose, joints[NEAR])) });
    const appear = ease((w - .55) / .4);
    view.eyes.forEach((e, i) => {
      if (appear > .001 && e.width > .01)
        out.push({ color: "eye", d: oval(eyes[i], eyeRadius * e.width * appear, eyeRadius * pose.blink * appear, pose.tilt) });
    });
    if (beak && pose.tuck <= .5) out.push(beak);
    return out;
  }

  const rest = { travel: 0, heading: 0, bank: 0, sweep: 0, sweepTips: 0, profile: 0, fold: 0, fan: 0, legs: 0,
    perched: 0, dip: 0, look: 0, tilt: 0, blink: 1, gaze: 0, tuck: 0, fluff: 0 };
  const shade = k => `color-mix(in srgb, var(--feather) ${(100 * k).toFixed(0)}%, var(--body))`;
  return {
    ease, parts, feetDepth, feetMiddle,
    pose: changes => ({ ...rest, ...changes }),
    // Standing, its face `look` of the way toward you, as RavenPose.perched. A body that
    // sinks by `dip` keeps its feet where they are.
    perched: changes => ({ ...rest, profile: 1, fold: 1, legs: 1, perched: 1, look: 1, ...changes }),

    // In an SVG whose viewBox has its feet at feetMiddle, feetDepth. Colors come from CSS.
    paint(svg, pose) {
      const shapes = parts(pose);
      while (svg.children.length > shapes.length) svg.lastChild.remove();
      shapes.forEach((s, i) => {
        const node = svg.children[i] || svg.appendChild(document.createElementNS("http://www.w3.org/2000/svg", "path"));
        const color = s.color === "beak" ? shade(s.shade) : `var(--${s.color})`;
        node.setAttribute("d", s.d);
        node.setAttribute("transform", `translate(0 ${pose.dip.toFixed(1)})`);
        node.setAttribute("style", s.width ? `fill:none;stroke:${color};stroke-width:${s.width.toFixed(1)}`
          : `fill:${color};opacity:${(s.opacity ?? 1).toFixed(2)}`);
      });
    },

    // On a canvas already moved, turned and sized to the bird. The gap cuts only the far wing.
    draw(ctx, pose, colors) {
      const far = parts(pose), wingPath = new Path2D(far[0].d);
      for (const s of far) {
        const shape = new Path2D(s.d);
        ctx.save();
        if (s.color === "gap") ctx.clip(wingPath);
        ctx.globalAlpha *= s.opacity ?? 1;
        ctx.lineCap = ctx.lineJoin = "round";
        ctx.lineWidth = s.width || 0;
        ctx.fillStyle = ctx.strokeStyle = s.color === "beak" ? colors.beak(s.shade) : colors[s.color];
        if (s.width) ctx.stroke(shape); else ctx.fill(shape);
        ctx.restore();
      }
    },
  };
})();

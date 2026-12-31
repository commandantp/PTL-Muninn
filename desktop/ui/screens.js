"use strict";
/* What is drawn. Every text goes in as text, never as HTML: a file or a card can have
   any name. */

function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const node = document.createElement(name || "div");
  if (classes.length) node.className = classes.join(" ");
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className += " " + value;
    else if (["value", "checked", "disabled", "selected"].includes(key)) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat(9).filter((c) => c !== null && c !== undefined && c !== false && c !== ""));
  return node;
}

const ICONS = {
  calendar: "M3 5H21V21H3ZM7 3V7M17 3V7M3 10H21M8 14H9M14 14H15M8 17H9",
  download: "M12 2V15M7 10L12 15L17 10M6 6H3V21H21V6H18",
  photo: "M4 5h16v14H4zM4 16l5-5 4 4 2-2 5 5M15.5 9.5h.01", video: "M3 6h12v12H3zM15 11l6-4v10l-6-4z",
  folder: "M3 6h6l2 2h10v11H3z", folderIn: "M3 6h6l2 2h10v11H3zM12 11v5M9.8 14l2.2 2.2 2.2-2.2", folderAdd: "M3 6h6l2 2h10v11H3zM12 11v5M9.5 13.5h5",
  card: "M6 3h9l4 4v14H6zM9 6v3M12 6v3M15 7v2", drive: "M4 7h16v10H4zM7 14h6M17 14h.01", tray: "M4 13l3-8h10l3 8v6H4zM4 13h5l1 2h4l1-2h5",
  star: "M12 4l2.5 5.2 5.5.7-4 3.9 1 5.6-5-2.8-5 2.8 1-5.6-4-3.9 5.5-.7z", check: "M12 3a9 9 0 100 18 9 9 0 000-18zM8 12l3 3 5-6",
  clock: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2", cross: "M12 3a9 9 0 100 18 9 9 0 000-18zM9 9l6 6M15 9l-6 6",
  ask: "M12 3a9 9 0 100 18 9 9 0 000-18zM9.5 9.5a2.5 2.5 0 114 2c-1 .7-1.500 1.200-1.500 2M12 17h.01", warn: "M12 4l9 16H3zM12 10v4M12 17h.01",
  shield: "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM12 8v5M12 16h.01", shieldOk: "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM8.500 12l2.500 2.500 4.500-5",
  gear: "M12 9a3 3 0 100 6 3 3 0 000-6zM12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.200 2.200M16.200 16.200l2.200 2.200M18.400 5.600l-2.200 2.200M7.800 16.200l-2.200 2.200",
  eject: "M12 5l7 8H5zM5 18h14", open: "M5 5h14v14H5zM10 14l5-5M11 9h4v4", trash: "M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13",
  right: "M9 5l7 7-7 7", down: "M5 9l7 7 7-7", sign: "M12 3v18M6 6h11l3 3-3 3H6z", copy: "M8 8h11v12H8zM5 16V4h11", name: "M4 12V5h7l9 9-7 7z",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", "i");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}
/* "**12** already imported": the number in bold. */
const rich = (text) => text.split("**").map((part, i) => (i % 2 ? h("b", {}, part) : part));

/* ---- pieces ---- */

const tile = (name) => h(".tile", {}, icon(name));
const sdMark = (kind) => { const i = icon("card");
  i.firstChild.setAttribute("d", "M6 3H16L19 6V20Q19 21 18 21H6Q5 21 5 20V4Q5 3 6 3ZM6.5 4.6v1.3M8 4.6v1.3M9.5 4.6v1.3M11 4.6v1.3M12.5 4.6v1.3M14 4.6v1.3M15.5 4.6v1.3");
  i.classList.add("sd"); if (kind) i.classList.add(kind); return i; };
const line = (name, text, tone = "") => h(".line", { class: tone }, icon(name), h("div", {}, rich(text)));
const caption = (name, text) => h(".caption", {}, icon(name), text);
const button = (tag, label, onclick, { main = false, icon: sign, disabled = false, small = false, title } = {}) =>
  h("button.btn", { class: (main ? "main " : "") + (small ? "small " : "") + (S.working && S.busy === tag ? "lit" : ""),
    onclick, disabled: disabled || S.working, title, "data-key": "b:" + tag }, sign && icon(sign), label);
function page(title, subtitle, { mark, lead, leadOk } = {}, ...body) {
  return h(".page", {}, h(".head", {}, mark && h(".mark", {}, mark),
    h("h1", {}, lead && h("span.warnmark", { class: leadOk ? "ok" : "" }, icon(lead)), title), subtitle && h("p", {}, subtitle)), ...body);
}
const actions = (...items) => h(".actions", {}, ...items);
function choice(name, title, detail, onclick, { on = false, meta, more, tag, next, busy, slim, disabled } = {}) {
  return h("button.choice", { class: (on ? "on " : "") + (slim ? "slim " : "") + (S.working && S.busy === busy ? "lit" : ""),
    onclick, disabled: disabled || S.working, "aria-pressed": on ? "true" : undefined }, icon(name),
  h(".grow", {}, h(".t", {}, title, tag && h("span.tag", {}, tag)), detail && h(".d", {}, detail)),
  (meta || more) && h(".meta", {}, meta, more && h(".sub", {}, more)), next && icon("right"));
}
const folderRow = (name, folder, count, strong = false) => choice(name, readable(folder.path), "", () => openFolder(folder), { on: strong, meta: count, slim: true });
const sidecars = (coming) => (coming?.sidecars > 0 ? t("import.sidecars", { n: coming.sidecars }) : "");
const meter = (done, total) => h(".meter", { class: total > 0 ? "" : "wait", role: "progressbar" },
  h("i", { style: total > 0 ? `width:${Math.min(100, done / total * 100)}%` : undefined }));

function transferPage(comparing) {
  const p = S.progress, kinds = comparing ? [] : runKinds();
  const done = comparing ? p.done : p.files_done, total = comparing ? p.total : p.files_total;
  const title = comparing ? t("compare.title") : t("running.title", { drive: targetName() });
  return page(title, h("span.transfer-source", {}, sdMark(), t("running.subtitle")), {},
    h(".center", {},
      h(".transfer-count", {}, rich(t("running.files", { done: done ?? 0, n: total ?? 0 }))),
      kinds.length > 0 && h(".transfer-kinds", {}, kinds.map(({ kind, count }) =>
        h("span", {}, icon(kind), t("count." + kind + "s", { n: count }))))),
    h(".transfer-track", {}, sdMark(),
      comparing ? meter(done, total) : meter(p.bytes_done, p.bytes_total), icon("drive")),
    h(".between.transfer-file", {},
      h("span.mono.muted.select", { title: p.file }, p.file || "\u00a0"),
      !comparing && p.bytes_total > 0 && h("span", {}, t("progress.bytes", { done: bytes(p.bytes_done), total: bytes(p.bytes_total) }))),
    !comparing && h(".steps", {}, [["copy", "copy"], ["check", "shieldOk"], ["name", "name"]].map(([key, sign]) =>
      h("span", { class: p.phase === key ? "now" : "" }, icon(sign), t("running.step." + key)))),
    h(".sub.center", {}, comparing ? t("compare.note", { drive: driveName() }) : t("running.note")),
    actions(h("button.btn", { onclick: cancelRun, "data-key": "cancel" }, t("common.cancel"))));
}

function safePanel() {
  const { safe, copies, why = [], reasons = [], counts = {}, places = [] } = S.safe;
  const backup = driveLabel(places.find((p) => p.role === "backup")?.name);
  const because = reasons.slice(0, 3).map((said, i) => {
    let key = "why." + why[i]?.code;
    if (!backup && hasKey(key + ".unset")) key += ".unset";
    return hasKey(key) ? t(key, { n: why[i].count, drive: driveName(), backup }) : sentence(said);
  });
  if (counts.not_kept > 0) because.push(t("safe.not_kept", { n: counts.not_kept }));
  return h(".panel.stack", {},
    h("div", {}, h("span.muted", {}, t("safe.copies") + " "), " ", h("b", {}, t("safe.of_two", { n: copies }))),
    places.length > 0 && h(".two", {}, places.map((p) => {
      const full = p.connected && p.of > 0 && p.files >= p.of;
      const unseen = p.role === "backup" ? reason("backup_away") : 0;
      const quick = p.role === "working" ? quickLook() : 0;
      const missing = Math.max(0, p.of - p.files - unseen - quick);
      const files = (n, key) => rich("**" + t("count.files", { n }) + "** " + t(key));
      const row = (sign, tone, n, key) => n > 0 && h(".line", { class: tone }, icon(sign), h("div", {}, files(n, key)));
      return h(".place", { class: full ? "ok" : "no" }, h(".n", {}, driveLabel(p.name)),
        h(".sub", { class: full ? "green" : "amber" }, t(p.role === "backup" ? "settings.backup" : "settings.working")),
        !p.connected && line("drive", t("place.away"), "amber"), row("check", "green", p.files, "place.held"),
        row("clock", "amber", quick, "place.quick"), row("ask", "amber", unseen, "place.unseen"),
        row("warn", "amber", missing, "place.missing"),
        p.role === "working" && offersCompare() && h(".line", {}, button("compare", t("compare.button"), compare, { small: true })));
    })),
    h(".notice", { class: safe ? "ok" : "" }, icon(safe ? "shieldOk" : "shield"),
      h("div", {}, h("strong", {}, t(safe ? "safe.yes" : "safe.no")), because.map((text) => h("div", {}, text)))),
    S.note && h("div", {}, S.note));
}

function copyPanel() {
  const drive = driveOf("backup"), here = drive.connected;
  const like = S.settings.import?.backup_layout === "import" ? ".import" : "";
  const counted = here && S.screen === "done" && S.room?.drives?.find((d) => d.role === "backup" && d.connected);
  return h(".panel.between", { style: "align-items:center" }, h("div", {},
    h("b", {}, t("cardcopy.title" + like, { drive: backupName() })),
    h(".sub", {}, here ? t("cardcopy.detail" + like, { working: driveName() }) : t("cardcopy.away" + like, { drive: backupName() })),
    counted && shortWays(counted, false).map((text) => line("warn", text, "amber"))),
  button("card_copy", t("cardcopy.button" + like), copyCard, { main: true, icon: "card", disabled: !here }));
}

const footButtons = (eject) => [
  offersProject() && button("project", t("home.new_project"), () => askProject(), { icon: "folderAdd", title: t("home.new_project.help") }),
  eject && button("eject", t("common.eject"), ejectCard, { icon: "eject" })];

function unfinishedPanel(run) {
  return h(".panel.stack.center", { style: "border-color:var(--amber)" },
    h("b", {}, t(run.kind === "field_backup" ? "unfinished.title.backup" : "unfinished.title.import")),
    h(".sub", {}, t("unfinished.left", { n: run.left || 0 }),
      run.done != null && " " + t("unfinished.done", { n: run.done })),
    actions(button("drop", t("unfinished.drop"), () => giveUp(run.session)),
      button("resume", t("common.continue"), () => resume(run.session), { main: true })));
}

/* ---- screens ---- */

const SCREENS = {
  starting: () => page(t("starting.title"), t("starting.subtitle"), { mark: sdMark() }, meter(0, 0)),

  welcome: welcomePage,

  home() {
    const o = S.overview, foot = h(".sub.center", {}, t("home.card"));
    const refused = S.refused.map((r) => line("warn", t("failure.ui.not_permitted", { folder: r.root }), "amber"));
    const folders = o?.inbox?.folders || [], clips = o?.videos_inbox;
    const held = folders.reduce((n, f) => n + f.photos + f.videos + f.others, 0);
    if (!o?.working?.connected || (!held && !clips?.videos && !o.sorted?.imports && !o.projects.length && !S.doneProject)) {
      const away = driveOf("working") && !driveOf("working").connected;
      return page(t("nocard.title"), t("nocard.subtitle"), { mark: sdMark("waiting") }, refused,
        away && line("drive", t("settings.drive.away", { drive: driveName() }), "amber"),
        S.homeNote && homeNote(), actions(...footButtons(false)));
    }
    const of = (key) => folders.find((f) => f.key === key) || { photos: 0, videos: 0, others: 0, path: "" };
    const cull = of("to_cull"), pick = of("to_import"), bin = of("to_delete");
    const toOrganize = clips?.videos || 0, waits = cull.photos + pick.photos + toOrganize > 0;
    const sorted = o.sorted || {}, homes = sorted.folders || [];
    const titles = [];
    if (cull.photos) titles.push(t("home.title.cull", { n: cull.photos }));
    else if (pick.photos) titles.push(t("home.title.import", { n: pick.photos, folder: whole(lastPart(pick.path)) }));
    if (toOrganize) titles.push(t("home.title.organize", { n: toOrganize }));
    if (o.projects.length) titles.push(t("home.title.projects", { n: o.projects.length }));
    const caughtUp = !titles.length && (sorted.kept || 0) + (sorted.cleared || 0) + bin.photos + bin.videos + bin.others > 0;
    const drive = driveName(), inbox = whole(lastPart(o.inbox.path)), videos = whole((clips?.path || "").split("/")[0]);
    const subtitle = caughtUp ? t("home.subtitle.caught_up", { drive }) : !waits ? t("home.subtitle.empty", { inbox, drive })
      : toOrganize && cull.photos + pick.photos ? t("home.subtitle.both", { inbox, videos, drive })
        : t("home.subtitle", { inbox: toOrganize ? videos : inbox, drive }) + (cull.photos && cull.from ? " · " + days(cull.from, cull.to) : "");
    const rows = [[cull, "photo", cull.photos > 0], [pick, "star"], [bin, "trash"], ...(clips ? [[clips, "video", toOrganize > 0 && !cull.photos]] : [])];
    const size = (f) => f.photos + f.videos + f.others;
    const row = ([f, sign, strong]) => folderRow(sign, { root: o.working.root, path: f.path }, size(f) ? counted(f.photos, f.videos, f.others) : t("home.folder.empty"), strong);
    const empty = rows.filter(([f]) => !size(f));
    const clearable = size(cull) > 0 && Boolean(sorted.kept || pick.photos);
    return page(titles.join("\n") || t(caughtUp ? "home.title.caught_up" : "home.title.empty"), subtitle, { mark: tile("tray") }, refused,
      o.projects.length > 0 && caption("tray", t("home.main_inbox")),
      h(".stack", {}, rows.filter(([f]) => size(f)).map(row),
        empty.length > 0 && h("button.link", { onclick() { S.emptyOpen = !S.emptyOpen; render(); }, "aria-expanded": String(S.emptyOpen) },
          icon(S.emptyOpen ? "down" : "right"), t(S.emptyOpen ? "home.empty_folders.hide" : "home.empty_folders.show")),
        S.emptyOpen && empty.map(row)),
      homes.length > 0 && h(".stack", {}, caption("check", t("home.kept")),
        homes.slice(0, 2).map(f => folderRow("photo", { root: o.working.root, path: f.path },
          t("count.photos", { n: f.photos }), false)),
        homes.length > 2 && h(".sub", {}, t("home.more_folders", { n: homes.length - 2 }))),
      o.projects.length > 0 && h(".stack", {}, caption("folder", t("home.projects")), o.projects.map((p) => {
        const at = pastDay(p.last);
        return h(".between", { style: "align-items:center" }, choice("folder", readable(p.folder),
          counted(p.photos, p.videos) + " · " + (at ? t("home.project.day", { day: at }) : t("home.project.today")), () => openOnWorking(p.folder), { slim: true }),
        button("done:" + p.folder, t("home.mark_done"), () => markProjectDone(p), { small: true, title: t("home.mark_done.help") }));
      })),
      S.doneProject && h(".line", { style: "justify-content:center" }, t("home.project_done", { folder: readable(S.doneProject.folder) }),
        h("button.link", { onclick: undoProjectDone }, t("common.undo"))),
      S.homeNote && homeNote(),
      actions(clearable && button("clear", t("home.clear"), askClear, { icon: "trash", title: t("home.clear.help", { from: whole(lastPart(cull.path)), to: whole(lastPart(bin.path)) }) }),
        ...footButtons(false)), foot);
  },

  clear() {
    const folders = S.overview?.inbox?.folders || [], of = (k) => folders.find((f) => f.key === k) || {};
    const cull = of("to_cull"), pick = of("to_import"), folder = whole(lastPart(of("to_delete").path)), kept = S.overview?.sorted?.kept || 0;
    const what = counted(cull.photos, cull.videos, cull.others);
    return page(t("clear.title", { what, folder }), t("clear.subtitle", { from: whole(lastPart(cull.path)), folder }), { mark: tile("trash") },
      h(".panel.between", {}, line("photo", whole(lastPart(cull.path))), icon("right"),
        h("div", {}, line("trash", folder), h(".sub", {}, t("clear.kept_there")))),
      h(".panel.stack", {}, line(kept ? "check" : "warn", kept ? t("clear.fact.kept", { n: kept }) : t("clear.fact.none"), kept ? "green" : "amber"),
        pick.photos > 0 && line("star", t("clear.fact.to_import", { n: pick.photos, folder: whole(lastPart(pick.path)) })),
        line("card", t("clear.fact.card"))),
      actions(button("back", t("common.back"), () => request("back", showHome)), button("clear", t("clear.confirm", { what }), clearRest, { main: true })));
  },

  reading() {
    return page(S.learning ? t("reading.drive.title", { drive: driveName() }) : t("reading.card.title"),
      S.learning ? t("reading.drive.subtitle", { drive: driveName() }) : t("reading.card.subtitle"), { mark: S.learning ? tile("drive") : sdMark() },
      meter(S.readDone, S.readTotal), S.learningFolder && S.learning && h(".sub.center", {}, readable(S.learningFolder)));
  },

  card() {
    const s = S.plan.summary, isNew = cardHasNew(), run = unfinishedRun(), drive = driveName(), backup = driveOf("backup");
    const asksOld = S.plan.needs.some((n) => n.type === "old_photos");
    const offersCopy = backup && lacksCardCopy() && S.settings.import?.backup_card !== "never";
    const box = (kind, sign, label, plain) => {
      const c = s.by_kind?.[kind] || {};
      const rows = [["with_marks", "rated", "star", "amber"], ["already_imported", "imported", "check"], ["old_left_out", "older", "clock"],
        ["seen_not_kept", "not_kept", "cross"], ["lost_track", "lost", "ask", "amber"], ["changed", "changed", "copy", "amber"], ["unreadable", "unreadable", "warn", "amber"]]
        .filter(([field]) => c[field] > 0).map(([field, key, icn, tone]) => [line(icn, t("card.row." + key, { n: c[field], drive }), tone),
          field === "old_left_out" && kind === "photo" && asksOld && h(".sub", {}, t("card.older.review"))]);
      return h(".panel", {}, isNew ? [h(".count", {}, icon(sign), number(c.new)), h(".kind", {}, t(label, { n: c.new || 0 }))]
        : h(".kind", { style: "display:flex;gap:9px" }, h("span.amber", {}, icon(sign)), t(plain)), rows.length > 0 && h(".rows", {}, rows));
    };
    const names = S.settings.names || {};
    const renames = (names.rename_photos && names.photo !== "{current_filename}") || (names.rename_videos && names.video !== "{current_filename}");
    const range = days(s.from || S.scan.from, s.to || S.scan.to);
    const short = isNew || offersCopy ? (S.room?.drives || []).filter((d) => d.connected).flatMap((d) => shortWays(d, isNew)) : [];
    return page(t(isNew ? "card.title.new" : "card.title.nothing"), [S.scan.label, range].filter(Boolean).join(" · "),
      { mark: sdMark(), lead: !isNew && "check", leadOk: true },
      h(".two", {}, box("photo", "photo", "card.photos", "card.kind.photos"), box("video", "video", "card.videos", "card.kind.videos")),
      short.map((text) => line("warn", text, "amber")),
      s.unrecognised > 0 && line("warn", t("card.fact.unrecognised", { n: s.unrecognised }), "amber"),
      !isNew && !run && S.safe ? [safePanel(), offersCopy && copyPanel()] : S.note && line("warn", S.note, "amber"),
      run ? unfinishedPanel(run) : [isNew && h("h2", {}, t("card.question")),
        isNew && choice("folderIn", t("card.import.title"), t(renames ? "card.import.detail" : "card.import.detail.same_names"), () => choose("clean_import"),
          { on: true, meta: counted(s.coming?.photos, s.coming?.videos, s.coming?.files), more: sidecars(s.coming), busy: "clean_import" }),
        choice("card", t("card.backup.title"), t("card.backup.detail"), () => choose("field_backup"),
          { meta: t("count.files", { n: S.scan.files }) + " · " + bytes(S.scan.bytes), busy: "field_backup" }),
        actions(...footButtons(!isNew))]);
  },

  question() {
    const n = need(), back = button("back", t("common.back"), backToCard), make = QUESTIONS[n.type];
    return make ? make(n, back) : page(t("blocked.unknown.title"), n.type, { mark: tile("ask") }, actions(back));
  },

  pick() {
    const words = S.search.trim().toLowerCase(), found = S.projects.filter((p) => p.folder.toLowerCase().includes(words)), p = S.picked;
    const kinds = S.plan.summary.by_kind;
    const goes = (kind, field) => kinds?.[kind]?.new > 0 && h(".between", {}, h("span.mono", {}, readable(p[field]), p.new.includes(p[field]) && h("span.tag.green", {}, t("pick.new"))),
      h("b", {}, t(`count.${field}`, { n: kinds[kind].new })));
    return page(t("pick.title"), t("pick.subtitle", { drive: driveName() }), {},
      h("input", { type: "text", placeholder: t("pick.search"), "aria-label": t("pick.search"), value: S.search, "data-key": "search", oninput(e) { S.search = e.target.value; render(); } }),
      found.length ? h(".stack", { style: "max-height:260px;overflow:auto;padding:1px" }, found.map((one) => choice("folder", readable(one.folder), "", () => { S.picked = one; S.note = ""; render(); },
        { on: one.folder === p?.folder, slim: true, tag: one.layout === "other" && t("pick.other_layout"),
          meta: !one.last_import ? t("pick.never") : pastDay(one.last_import) ? t("pick.last.day", { day: pastDay(one.last_import) }) : t("pick.last.today") })))
        : h(".sub", {}, S.projects.length ? t("pick.no_match") : t("pick.none", { drive: driveName() })),
      h("button.link", { onclick: pickFolder, disabled: S.working }, icon("folder"), t("pick.finder")),
      S.note && line("warn", S.note, "amber"),
      p && h(".panel.stack", {}, caption("folderIn", t("pick.caption")), h("b", {}, readable(p.folder)), goes("photo", "photos"), goes("video", "videos"),
        p.layout === "other" && h(".sub", {}, t("pick.other_note"))),
      actions(button("back", t("common.back"), () => { S.note = ""; show("question"); }),
        button("import", t("where.import_into", { name: whole(p?.name || "") }), () => answer({ into: p.folder }, "import"), { main: true, disabled: !p })));
  },

  project() {
    const p = S.project, shown = p.shown, kind = p.forImport ? ".import" : "", drive = driveName();
    const set = (field) => (e) => { p[field] = field === "day" ? Number(e.target.value) : e.target.value; projectChanged(); };
    const go = (e) => { if (e.key === "Enter" && !e.isComposing && !shown.exists) createProject(); };
    return page(t("project.title" + kind), t("project.subtitle" + kind, { drive }), { mark: tile("folderAdd") },
      h(".panel.stack", {},
        h(".actions", { style: "margin:0;justify-content:flex-start" },
          h("input", { type: "text", placeholder: t("project.prompt"), "aria-label": t("project.prompt"), value: p.word, "data-key": "word", autofocus: "1", oninput: set("word"), onkeydown: go, style: "flex:1" }),
          h("select", { onchange: set("month"), "data-key": "month", "aria-label": monthName(p.month) }, shown.months.map((m) => h("option", { value: m, selected: m === p.month }, monthName(m)))),
          shown.days > 0 && h("select", { onchange: set("day"), "data-key": "day", "aria-label": t("project.day") },
            Array.from({ length: shown.days }, (_, i) => h("option", { value: i + 1, selected: i + 1 === p.day }, i + 1)))),
        (shown.words || []).map((w) => h(".set", {}, h("label", { for: "w-" + w.name }, w.name), h("input", { type: "text", id: "w-" + w.name, placeholder: w.example, value: p.values[w.name] || "",
          "data-key": "w:" + w.name, oninput(e) { p.values[w.name] = e.target.value; projectChanged(); }, onkeydown: go }))),
        h(".sub", {}, t(shown.words?.length ? "project.fact.words" : "project.fact.empty"))),
      h(".panel.stack", {}, caption("folder", t("project.caption", { drive })), h("b", {}, readable(shown.name)), shown.subfolders.map((f) => h(".mono.muted", {}, "└ " + readable(f.startsWith(shown.name + "/") ? f.slice(shown.name.length + 1) : f)))),
      shown.exists ? line("warn", t("project.taken"), "amber")
        : shown.existing.length > 0 && line("folder", t("project.others", { month: monthName(p.month), folders: listed(shown.existing.slice(0, 3).map(readable)) })),
      actions(button("back", t("common.back"), backFromProject), button("create", t("project.create" + kind), createProject, { main: true, disabled: shown.exists })));
  },

  running() { return transferPage(false); },

  comparing() { return transferPage(true); },

  done() {
    const main = S.before || S.result, copy = S.before ? S.result.folders : [], backup = main.kind === "field_backup" && main.layout !== "import";
    const sum = (key) => main.folders.reduce((n, f) => n + f[key], 0), said = (f, asCard) => (asCard ? t("count.files", { n: f.files }) : counted(f.photos, f.videos, f.files));
    const what = backup ? t("count.files", { n: sum("files") }) : counted(sum("photos"), sum("videos"), sum("files"));
    const runs = [S.before, S.result].filter(Boolean), failed = runs.reduce((n, r) => n + r.failed, 0);
    const byImport = S.result.layout === "import", offer = S.result.card_copy;
    const offersCopy = !S.before && offer && driveOf("backup") && lacksCardCopy() && (offer.wanted !== "never" || S.result.kind === "field_backup");
    return page(!main.folders.length ? t("done.title") : t(backup ? "done.title.backup" : "done.title.import",
      { what, n: backup ? sum("files") : sum("photos") + sum("videos"), drive: S.before ? driveName() : targetName() }),
    main.into && t("done.into", { folder: readable(main.into) }), { mark: !failed && sdMark("done"), lead: failed ? "warn" : "check", leadOk: !failed },
    failed > 0 && failedFiles(runs, failed),
    main.folders.length > 0 && h(".stack", {}, caption("folder", t("common.open_finder")), main.folders.map((f, i) =>
      folderRow(backup ? "card" : !f.videos ? "photo" : !f.photos ? "video" : "folder", f, said(f, backup), i === 0))),
    copy.length > 0 && h(".stack", {}, caption("drive", t(byImport ? "cardcopy.done.import" : "cardcopy.done", { drive: backupName() })),
      copy.map((f) => folderRow(byImport ? "folder" : "card", f, said(f, !byImport)))),
    safePanel(), offersCopy && copyPanel(), actions(...footButtons(true)));
  },

  stopped() {
    const r = S.result, key = "stop." + r.reason_code, cancelled = r.state === "cancelled";
    return page(t(cancelled ? "stopped.title.cancelled" : "stopped.title.cut"), hasKey(key) ? t(key, { drive: targetName() }) : failureSentence(r.reason_code, {}), { lead: "warn" },
      h(".panel.stack", {}, line("check", t("stopped.fact.done", { done: r.done, n: r.files }), "green"), r.left > 0 && line("clock", t("stopped.fact.left", { n: r.left }), "amber")),
      r.failed > 0 && failedFiles([r], r.failed),
      actions(button("again", t("common.later"), startOver), button("resume", t("common.continue"), () => resume(r.id), { main: true })));
  },

  failure() {
    const { code, message, details } = S.error;
    const role = code === "volume_not_found" && !details.ui_reason ? (details.drive || "").split(" ")[0] : "", away = driveOf(role)?.name;
    const technical = [code, message, details.stderr].filter(Boolean).join("\n");
    const report = () => bridge.report([failureSentence(code, details), technical].join("\n\n")).catch((e) => console.error(e));
    const title = code === "history" ? t("failure.history.title") : t("failure.title");
    return page(away ? t(`failure.away.${role}.title`) : title, away ? t("failure.away." + role, { drive: driveLabel(away) }) : failureSentence(code, details), { lead: "warn" },
      line("card", t("failure.fact"), "green"),
      !away && h(".stack", {}, h("button.link", { onclick() { S.detailsOpen = !S.detailsOpen; render(); }, "aria-expanded": String(S.detailsOpen) }, icon(S.detailsOpen ? "down" : "right"), t("failure.ui.details")),
        h("button.link", { onclick: report }, icon("ask"), t("report.button")),
        S.detailsOpen && h(".panel.mono.select", { style: "white-space:pre-wrap" }, technical)),
      actions(["volume_not_found", "volume_mismatch", "config", "not_permitted"].includes(code) && button("settings", t("common.settings"), openSettings),
        canStartNewHistory(code, details) && button("new_history", t("failure.history.new"), startNewHistory),
        button("again", t("common.try_again"), startOver, { main: true })));
  },

  settings: () => settingsScreen(),
};

const homeNote = () => h(".line.green", { style: "justify-content:center" }, icon("check"), S.homeNote,
  S.homeNoteFolder && h("button.link", { onclick: () => openOnWorking(S.homeNoteFolder) }, t("common.open_finder")));

function failedFiles(runs, failed) {
  const files = runs.flatMap((r) => (r.failures || []).map((f) => ({ ...f, drive: r.to === "backup" ? backupName() : driveName() })));
  return h(".panel.stack", { style: "border-color:var(--amber)" }, h("b.amber", {}, t("done.failed.title", { n: failed })), h(".sub", {}, t("done.failed", { n: failed })),
    h("button.link", { onclick() { S.failuresOpen = !S.failuresOpen; render(); }, "aria-expanded": String(S.failuresOpen) }, icon(S.failuresOpen ? "down" : "right"), t(S.failuresOpen ? "done.failed.hide" : "done.failed.show")),
    S.failuresOpen && h(".stack", { style: "max-height:240px;overflow:auto" }, files.map((f) => h("div", {}, h(".mono.select", {}, f.path || f.file),
      h(".sub", {}, t(hasKey("done.failure." + f.code) ? "done.failure." + f.code : "failure.ui.file_unknown", { drive: f.drive })))),
    failed > files.length && h(".sub", {}, t("done.failed.more", { n: failed - files.length }))));
}

const QUESTIONS = {
  where(n, back) {
    const p = n.project, folders = S.settings.folders, kinds = S.plan.summary.by_kind, chosen = S.whereChoice, into = p && chosen === p.folder;
    const set = (folder) => () => { S.whereChoice = folder; render(); };
    return page(t("where.title"), [counted(kinds.photo.new, kinds.video.new), whole(S.scan.label)].filter(Boolean).join(" · "), { mark: tile("sign") },
      h(".stack", {}, p && choice("folder", readable(p.folder), t("where.project.detail", { photos: readable(p.photos), videos: readable(p.videos) }), set(p.folder),
        { on: into, tag: n.choice === p.folder && t("where.last_used"), meta: p.last_import && (pastDay(p.last_import) || t("pick.last.today")) }),
      choice("tray", t("where.inbox"), t("where.inbox.detail", { inbox: whole(folders.inbox), videos: whole(folders.videos_inbox) }), set(""), { on: !chosen, tag: !n.choice && p && t("where.last_used") }),
      choice("folder", t("where.another"), t("where.another.detail", { drive: driveName() }), askPick, { next: true, busy: "another" }),
      choice("folderAdd", t("where.new"), t("where.new.detail"), () => askProject(true), { next: true, busy: "new" })),
      actions(back, button("import", into ? t("where.import_into", { name: whole(p.name) }) : t("where.import_inbox"), () => answer({ into: chosen }, "import"), { main: true })),
      h(".sub.center", {}, t("where.footer")));
  },

  already_culled(n, back) {
    const f = S.settings.folders, into = S.plan.summary.into, kinds = S.plan.summary.by_kind, all = kinds.photo.new, marked = kinds.photo.with_marks;
    const inbox = into ? readable(into.folder + "/" + into.inbox) : f.inbox, clips = into ? readable(into.folder + "/" + into.videos) : f.videos_inbox;
    return page(t("culled.title"), t("culled.subtitle", { n: marked, total: all }), { mark: tile("star") }, caption("tray", t("culled.caption", { inbox })),
      choice("photo", t("common.not_yet"), t("culled.no.detail", { to_cull: f.to_cull }), () => answer({ already_culled: false }, "no"), { meta: `${number(all)} → ${whole(f.to_cull)}`, busy: "no" }),
      choice("star", t("common.yes"), t("culled.yes.detail", { to_import: f.to_import }), () => answer({ already_culled: true }, "yes"),
        { meta: `${number(marked)} → ${whole(f.to_import)}`, more: all > marked && `${number(all - marked)} → ${whole(f.to_cull)}`, busy: "yes" }),
      kinds.video.new > 0 && line("video", t("culled.videos", { n: kinds.video.new, inbox: clips })), actions(back));
  },

  old_photos(n, back) {
    const s = S.plan.summary, kinds = s.by_kind, count = n.count, drive = driveName();
    const kind = !kinds.video.old_left_out ? "photos" : !kinds.photo.old_left_out ? "videos" : "both";
    const says = (yes, coming, detail) => h("button.choice.up", { class: yes ? "" : "on", disabled: S.working, onclick: () => answer({ include_old: yes, remember_skip: !yes }, yes ? "yes" : "no") },
      icon(yes ? "folderIn" : "cross"), h(".t", {}, t(yes ? "older.yes.title" : "older.no.title", { n: count })),
      coming && h(".d.amber", {}, t("older.imports", { what: counted(coming.photos, coming.videos, coming.files) })), coming && h(".d", {}, sidecars(coming)), h(".d", {}, detail));
    const names = (files, sign, tone, label) => files.length > 0 && h(".line", { class: tone }, icon(sign), h("div", {}, h("b", {}, label), h(".mono.select", {}, files.map(lastPart).join("   "))));
    const table = () => [line("check", t("before.checked", { n: n.known_on_drive, drive }), "green"), line("warn", t("before.not_checked", { drive }), "amber"), h(".sub", {}, t("before.files.hint")),
      h(".panel", { style: "padding:4px 6px;max-height:320px;overflow:auto" }, h("table", {}, h("tr", {}, ["day", "camera"].map((c) => h("th", {}, t("before.col." + c))),
        h("th.r", {}, t("before.col.card")), h("th.r", {}, t("before.col.there", { drive })), h("th.r", {}, t("before.col.not_there"))),
      n.days.flatMap((d) => {
        const key = d.day + " " + d.camera, open = S.dayFiles.has(key), flip = () => { if (open) S.dayFiles.delete(key); else S.dayFiles.add(key); render(); };
        return [h("tr.day", { onclick: flip, tabindex: "0", "data-key": "day:" + key, onkeydown(e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); flip(); } } }, h("td", {}, day(d.day)), h("td", {}, d.camera),
          h("td.r", {}, number(d.on_card)), h("td.r", {}, number(d.already)), h("td.r", {}, h("b.amber", {}, number(d.older)))),
        open && h("tr", {}, h("td", { colspan: "5" }, names(d.older_files, "warn", "amber", t("before.col.not_there")), names(d.already_files, "check", "green", t("before.col.there", { drive }))))];
      })))];
    const fresh = [kinds.photo.new > 0 && h("b", {}, t("count.new_photos", { n: kinds.photo.new })), kinds.video.new > 0 && h("b", {}, t("count.new_videos", { n: kinds.video.new }))].filter(Boolean);
    return page(t("older.title." + kind, { n: count }), t("older.subtitle." + (kind === "both" ? "mixed" : kind), { n: count }), { lead: "warn" },
      S.daysOpen ? table() : [h(".panel.line", {}, fresh.length ? [t("older.either"), ...fresh] : t("older.nothing_else")), h("h2", {}, t("older.question", { n: count })),
        h(".two", {}, says(false, s.coming, t("older.no.detail", { n: count })), says(true, s.coming_with_old, kind === "photos" && kinds.photo.new > 0
          ? t("older.yes.detail.photos", { n: count, to_cull: S.settings.folders.to_cull }) : t("older.yes.detail.plain", { n: count })))],
      line("warn", t(kind === "photos" ? "older.warning.photos" : "older.warning.mixed"), "amber"),
      actions(back, button("days", t(S.daysOpen ? "older.hide" : "older.show", { n: count }), () => { S.daysOpen = !S.daysOpen; render(); })));
  },

  unfinished_run: (n, back) => page(t("unfinished.first"), "", {}, unfinishedPanel(n), actions(back)),
  learn_drive: (n) => page(t("learn.title", { drive: driveName() }), t("learn.subtitle", { n: Array.isArray(n.folders) ? n.folders.length : n.folders }), { mark: tile("drive") },
    h(".panel.stack", {}, line("ask", t("learn.fact.why")), line("check", t("learn.fact.reads_only", { drive: driveName() }), "green"), line("clock", t("learn.fact.time")), line("warn", t("learn.fact.skip"), "amber")),
    actions(button("skip", t("common.skip"), skipLearn), button("learn", t("learn.read", { drive: driveName() }), learn, { main: true }))),
  space: (n, back) => page(t("space.title", { drive: targetName() }), t("space.subtitle", { needed: bytes(n.needed), free: bytes(n.free) }), { mark: tile("drive") }, actions(back)),
  destination_inside_source: (n, back) => page(t("blocked.inside.title"), t("blocked.inside.detail"), { mark: tile("drive") }, actions(back)),
  destination_read_only: (n, back) => page(t("blocked.readonly.title", { drive: targetName() }), t("blocked.readonly.detail"), { mark: tile("drive") }, actions(back)),
};

/* ---- settings ---- */

function settingsScreen() {
  const d = S.draft, layout = S.shown?.layout, f = d.folders;
  const wrong = (field) => { const i = issueOf(field); return i && h(".sub.amber", {}, hasKey("issue." + i.code) ? t("issue." + i.code) : t("failure.ui.config")); };
  const example = (name) => name && h(".sub", {}, h("i", {}, t("settings.tree.example", { name: readable(name) })));
  const text = (group, key, field = group + "." + key, label = field) => h("input.mono", { type: "text", value: d[group][key] || "", class: issueOf(field) ? "bad" : "", "data-key": field, "aria-label": label, spellcheck: "false",
    oninput(e) { d[group][key] = e.target.value; draftChanged(); } });
  const check = (group, key, label) => h("label.check", {}, h("input", { type: "checkbox", checked: d[group][key], "data-key": group + "." + key, onchange(e) { d[group][key] = e.target.checked; draftChanged(); } }), label);
  const select = (value, choices, onchange, label, bad) => h("select", { "aria-label": label, "data-key": "s:" + label, class: bad ? "bad" : "", onchange: (e) => onchange(e.target.value) },
    choices.map(([v, name]) => h("option", { value: v, selected: String(v) === String(value) }, name)));
  const pickOne = (group, key, choices, label) => select(d[group][key], choices, (v) => { d[group][key] = typeof d[group][key] === "number" ? Number(v) : typeof d[group][key] === "boolean" ? v === "true" : v; draftChanged(); }, label);
  const row = (label, ...body) => [h("label", {}, label), h(".field", {}, ...body)];

  function drive(field, role, label) {
    const own = d[field], volumes = S.volumes, state = shownDrive(role), away = !driveEmpty(own) && state && !state.connected;
    // Two drives can have one name: the disk ID tells them apart, then the place.
    const id = (v) => v.uuid || v.mount_point, current = own.path ? "own" : volumes.find((v) => (own.uuid ? v.uuid === own.uuid : own.name && v.name === own.name));
    const twice = (v) => volumes.filter((o) => o.name === v.name).length > 1 || /^[A-Z]:/.test(v.mount_point);
    const choices = [["", t(role === "backup" ? "settings.drive.none" : "settings.drive.choose")], ...volumes.map((v) => [id(v), v.name + (twice(v) ? ` (${v.mount_point})` : "")])];
    if (!driveEmpty(own) && (current === "own" || !current)) choices.push(["own", own.path || own.name]);
    choices.push(["folder", t("settings.drive.folder")]);
    const set = async (value) => {
      if (value === "own") return;
      if (value === "folder") {
        const path = await bridge.chooseFolder(own.path || "").catch(() => "");
        if (path) d[field] = { name: "", uuid: "", path };
      } else {
        const v = volumes.find((o) => id(o) === value);
        d[field] = v ? { name: v.name, uuid: v.uuid, path: v.uuid ? "" : v.mount_point } : { name: "", uuid: "", path: "" };
        if (v && !v.uuid) d[field].name = "";
      }
      draftChanged();
    };
    const problem = away && state.problem_code && state.problem_code !== "volume_not_found" ? failureSentence(state.problem_code, { ui_reason: state.problem_reason, path: state.problem_path })
      : away ? t("settings.drive.away", { drive: driveLabel(own.path || own.name) }) : "";
    return row(label, h(".check", {}, select(current === "own" || (!current && !driveEmpty(own)) ? "own" : current ? id(current) : "", choices, set, label, issueOf(field) || away),
      !driveEmpty(own) && h("span.dot", { class: away ? "warn" : "" })), wrong(field) || (problem && h(".sub.amber", {}, problem)), h(".sub", {}, t(`settings.${role}.help`)));
  }
  const like = d.import.backup_layout === "import" ? ".import" : "", hasBackup = !driveEmpty(d.backup_drive);
  const drives = h(".set", {}, drive("working_drive", "working", t("settings.working")), drive("backup_drive", "backup", t("settings.backup")),
    hasBackup && [row(t("settings.backup_layout"), pickOne("import", "backup_layout", [["card", t("settings.backup_layout.card")], ["import", t("settings.backup_layout.import")]], t("settings.backup_layout"))),
      row(t("settings.backup_card" + like), pickOne("import", "backup_card", ["ask", "always", "never"].map((v) => [v, t("settings.backup_card." + v)]), t("settings.backup_card")),
        h(".sub", {}, like ? t("settings.backup_layout.help", { working: driveLabel(d.working_drive.path || d.working_drive.name) || t("settings.tree.drive") }) : t("settings.backup_card.help", { folder: f.card_backups })))]);
  const note = line("shieldOk", t(hasBackup ? "settings.safe.note" : "settings.safe.note.unset"));

  const legend = (...rows) => h(".legend", {}, rows.map(([code, key]) => [h("code.mono", {}, code), h("span", {}, t(key))]));
  const dates = "{yyyy} {yy} {mm} {dd} {yyyymmdd}";
  const nameRow = (kind, field, sign) => {
    const made = layout && lastPart(layout[kind]);
    return h(".stack", { style: "gap:5px" }, h(".check", {}, icon(sign), h("b", {}, t(`card.kind.${kind}s`)), check("names", `rename_${kind}s`, t("settings.names.rename"))),
      d.names[`rename_${kind}s`] ? [text("names", field), wrong("names." + field), made && h("i.sub", {}, t("settings.names.example." + kind, { day: day(layout.day), name: made }))] : h(".sub", {}, t("settings.names.kept." + kind)));
  };
  const names = [h("div", {}, t("settings.names.lead")), legend(["{current_filename}", "settings.legend.name"], [dates, "settings.legend.date"]), nameRow("photo", "photo", "photo"), nameRow("video", "video", "video"),
    h(".sub", {}, t("settings.names.sidecars")), h(".sub", {}, t("settings.names.skip"))];

  const node = (level, key, says, shown) => h(".l" + level, {}, h("div", {}, text("folders", key), wrong("folders." + key), example(shown)), h(".sub", {}, says));
  const cameras = { per_camera: "settings.cameras.per_camera", action_apart: "settings.cameras.action_apart", together: "settings.cameras.together" };
  const modes = Object.entries(cameras).map(([v, key]) => [v, t(key)]);
  if (!cameras[d.video_cameras.mode]) modes.push([d.video_cameras.mode, d.video_cameras.mode]);
  const sample = previewFolders(layout);
  const projectExample = (index, field) => f[field]?.includes("{") && layout?.project_subfolders?.length === 2
    ? layout.project_subfolders[index].slice(layout.project_folder.length + 1) : "";
  const folders = [legend([dates, "settings.legend.date"], ["{project}", "settings.legend.project"], ["{card_name}", "settings.legend.card_name"], ["/", "settings.legend.slash"]),
    line("drive", driveEmpty(d.working_drive) ? t("settings.tree.drive") : driveLabel(d.working_drive.path || d.working_drive.name)),
    h(".tree", {}, node(0, "inbox", t("settings.tree.inbox")), node(1, "to_cull", t("settings.tree.to_cull")), node(1, "to_import", t("settings.tree.to_import")),
      sample.month && h(".l2", {}, line("folder", sample.month), h(".sub", {}, t("settings.tree.pick_month"))),
      node(0, "videos_inbox", t("settings.tree.videos_inbox")), node(1, "to_organize", t("settings.tree.to_organize")), node(2, "day_folder", t("settings.tree.day"), layout?.day_folder),
      h(".l2", {}, h("span.muted", {}, t("settings.cameras.label")), pickOne("video_cameras", "mode", modes, t("settings.cameras.label"))),
      sample.cameras.map(({ name, hint }, i) => h(".l3", {},
        h("div", {}, line("folder", t(i ? "settings.tree.camera_b" : "settings.tree.camera_a")), example(name)),
        h(".sub", {}, t("settings.tree." + hint)))),
      h(".l0", {}, h("span.muted", {}, t("settings.projects.label")), pickOne("folders", "project_folders", [["true", t("settings.projects.on")], ["false", t("settings.projects.off")]], t("settings.projects.label"))),
      f.project_folders ? [(f.project_words || []).map((w, i) => h(".l1", {}, h(".check", {}, ["name", "example"].map((key) => h("input", { type: "text", value: w[key] || "", placeholder: t("settings.words." + key), "aria-label": t("settings.words." + key), "data-key": key + i,
          class: key === "name" && issueOf("folders.project_words." + i) ? "bad" : "", oninput(e) { w[key] = e.target.value; draftChanged(); } }))),
        h("div", {}, h("button.btn.small", { title: t("settings.words.remove"), "aria-label": t("settings.words.remove"), onclick() { f.project_words.splice(i, 1); draftChanged(); } }, "×"), wrong("folders.project_words." + i)))),
        h(".l1", {}, h("div", {}, h("button.btn.small", { onclick() { (f.project_words ||= []).push({ name: "", example: "" }); draftChanged(); } }, t("settings.words.add"))), h(".sub", {}, t("settings.words.hint"))),
        node(0, "month_folder", t("settings.tree.month"), layout?.project_folder), node(1, "lightroom", t("settings.tree.lightroom"), projectExample(0, "lightroom")),
        node(1, "project_videos", t("settings.tree.project_videos"), projectExample(1, "project_videos")),
        (f.project_extra || []).map((value, i) => h(".l1", {}, h("div", {}, h("input.mono", { type: "text", value, "data-key": "extra" + i, "aria-label": t("settings.tree.add"), class: issueOf("folders.project_extra." + i) ? "bad" : "",
          oninput(e) { f.project_extra[i] = e.target.value; draftChanged(); } }), wrong("folders.project_extra." + i),
          example(value.includes("{") && layout?.project_extra?.[i]?.slice(layout.project_folder.length + 1))),
        h("div", {}, h("button.btn.small", { title: t("settings.tree.remove"), "aria-label": t("settings.tree.remove"), onclick() { f.project_extra.splice(i, 1); draftChanged(); } }, "×")))),
        !S.firstSetup && (f.project_extra || []).length < 8 &&
          h(".l1", {}, h("div", {}, h("button.btn.small", { onclick() { (f.project_extra ||= []).push(""); draftChanged(); } }, t("settings.tree.add"))), h(".sub", {}, t("settings.tree.more"))),
        !S.firstSetup && h(".l1", {}, h("b", {}, t("settings.project_photos.label")), pickOne("import", "project_photos", [["inbox", t("settings.project_photos.inbox", { inbox: f.inbox })], ["photo_folder", t("settings.project_photos.folder", { folder: f.lightroom })]], t("settings.project_photos.label"))),
        !S.firstSetup && h(".sub", { style: "display:block;margin-left:26px" }, d.import.project_photos === "photo_folder" ? t("settings.project_photos.folder.help", { folder: f.lightroom })
          : t("settings.project_photos.inbox.help", { switch: t("settings.where.ask"), inbox: f.inbox, to_cull: f.to_cull, to_import: f.to_import, videos: f.project_videos }))]
        : h(".sub", { style: "display:block" }, t("settings.tree.projects_off.hint")),
      node(0, "card_backups", t("settings.tree.card_backups")), node(1, "card_backup_folder", t("settings.tree.backup"), layout && lastPart(layout.card_backup)))];

  const section = t("settings.folders.title");
  const takes = [line("ask", t("settings.takes.lead")), !S.firstSetup && [h("b", {}, t("settings.where.title")), check("import", "ask_where", t("settings.where.ask")),
    h(".sub", {}, f.project_folders ? t("settings.where.help", { inbox: f.inbox, videos: f.videos_inbox, section }) : t("settings.where.off", { section }))],
    h("b", {}, t("settings.takes.marked")), h(".check", {}, t("settings.takes.stars"), pickOne("picks", "stars_min", [[0, t("settings.takes.stars.off")], ...[1, 2, 3, 4, 5].map((n) => [n, t("settings.takes.stars.n", { n })])], t("settings.takes.stars"))),
    check("picks", "color_labels", t("settings.takes.labels")), check("picks", "lightroom_flag", t("settings.takes.flag")), check("picks", "protected_in_camera", t("settings.takes.locked")),
    h(".sub", {}, t("settings.takes.marked.help", { to_import: f.to_import })),
    h("b", {}, t("settings.takes.old")), pickOne("import", "old_photos", ["ask", "leave_out", "include"].map((v) => [v, t("settings.takes.old." + v)]), t("settings.takes.old")), h(".sub", {}, t("settings.takes.old.help")),
    h("b", {}, t("settings.takes.xml.title")), check("names", "keep_clip_xml", t("settings.takes.xml")), h(".sub", {}, t("settings.takes.xml.help"))];

  const fold = (key, title, body) => {
    const bad = invalidSection(key), open = bad || !S.folded.has(key);
    return h(".panel.stack", {}, h("button.fold", { disabled: bad, "aria-expanded": String(open), "data-key": "fold:" + key, onclick() { if (open) S.folded.add(key); else S.folded.delete(key); render(); } }, icon(open ? "down" : "right"), title, bad && h("span.dot.warn")), open && body);
  };
  const structure = [(!layout || S.firstSetup) && h(".sub", { class: layout ? "" : "amber" },
    t(layout ? "settings.tree.intro" : "settings.example.none")), fold("names", t("settings.names.title"), names), fold("folders", section, folders), fold("takes", t("settings.takes.title"), takes)];
  const bar = (label, onclick, off) => h(".bar", {}, h("button.btn", { onclick: closeSettings, disabled: S.working, "data-key": "close" }, t("common.back")),
    h(".sub.amber.center", {}, S.settingsError || (S.shown?.issues.some((i) => i.code !== "missing") ? t("settings.fix") : "")), h("button.btn.main", { onclick, disabled: off || S.working, "data-key": "save" }, label));
  const top = (title, subtitle, ...body) => { const p = page(title, subtitle, {}, ...body); p.classList.add("top"); return p; };
  if (S.firstSetup && S.setupStep === 1)
    return top(t("setup.drives.title"), t("setup.drives.subtitle"), drives, note, bar(t("common.continue"), () => { S.setupStep = 2; document.getElementById("main").scrollTop = 0; render(); }, !drivesChosen()));
  if (S.firstSetup) return top(t("setup.structure.title"), "", structure, bar(t("common.continue"), saveSettings, !canSave()));
  return top(t("settings.title"), t("settings.subtitle"), caption("drive", t("settings.section.drives")), drives, note, caption("folder", t("settings.section.tree")), structure,
    caption("gear", t("settings.section.more")), windows.controls(), h("button.link", { onclick: tourSetup, disabled: S.working }, t("settings.link.welcome")),
    h("button.link", { onclick: () => bridge.report("").catch(e => console.error(e)) }, t("report.menu")),
    S.dataDir && h("button.link", { onclick: () => openFolder({ root: S.dataDir }) }, t("settings.data.show")),
    h(".sub.select", {}, t("settings.kept_in", { path: S.dataDir + (S.dataDir.includes("\\") ? "\\" : "/") + "settings.json" })), bar(t("common.save"), saveSettings, !canSave()));
}

/* ---- around the screen ---- */

function header() {
  const quiet = ["starting", "welcome", "settings"].includes(S.screen);
  const free = ["card", "done"].includes(S.screen);
  return [S.screen === "welcome" ? h(".introBack", {},
    S.tour && h("button.btn.small", { onclick: endTour, disabled: S.working }, t("common.back"))) : h(".logo", {}, h("img", { src: "logo.png", alt: "" }), h("b", {}, "PTL"), "Muninn"),
    !quiet && S.drives.filter((d) => d.name).map((d) => h(".pill", { class: d.connected ? "" : "off", title: t(d.role === "backup" ? "settings.backup" : "settings.working") },
      h("span", {}, h("i.dot", { class: d.connected ? "" : "off" }), driveLabel(d.name)), free && d.connected && d.free > 0 && t("card.room.free", { size: bytes(d.free) }))),
    ["welcome", "settings"].includes(S.screen) && h("select", { "aria-label": t("language.label"), "data-key": "language", onchange(e) { language = e.target.value; store.set("language", language); if (S.screen === "settings") draftChanged(); render(); } },
      LANGUAGES.map(([code, name]) => h("option", { value: code, selected: code === language }, name))),
    !quiet && !["reading", "running", "comparing"].includes(S.screen) && h("button.gear", { onclick: openSettings, title: t("common.settings"), "aria-label": t("common.settings"), disabled: S.working, "data-key": "gear" }, icon("gear"))];
}

let composing = false, drawn = "";
document.addEventListener("compositionstart", () => { composing = true; });
document.addEventListener("compositionend", () => { composing = false; render(); });

function render() {
  if (composing) return;                      // a word being written in Japanese or Chinese is left alone
  const main = document.getElementById("main"), at = document.activeElement, key = at?.dataset?.key;
  const range = key && at.type === "text" ? [at.selectionStart, at.selectionEnd] : null;
  const scroll = drawn === S.screen ? main.scrollTop : 0, inner = [...main.querySelectorAll("[style*=overflow]")].map((n) => n.scrollTop);
  document.documentElement.lang = language;
  document.getElementById("header").replaceChildren(...header().flat().filter(Boolean));
  main.querySelector(".welcomeFilm")?.stop();
  main.replaceChildren(SCREENS[S.screen]());
  document.getElementById("footer").replaceChildren(t("credit.made_by"), " · ", t("credit.contribution", { name: "Sebus066" }), " · ", h("button", { onclick: () => bridge.openUrl("coffee") }, t("credit.coffee")));
  windows.badge();
  placeRaven(main);
  main.scrollTop = scroll;
  if (drawn === S.screen) [...main.querySelectorAll("[style*=overflow]")].forEach((n, i) => { n.scrollTop = inner[i] || 0; });
  const next = key ? document.querySelector(`[data-key="${CSS.escape(key)}"]`) : drawn !== S.screen && main.querySelector("[autofocus]");
  if (next) { next.focus({ preventScroll: true }); if (range) next.setSelectionRange(...range); }
  drawn = S.screen;
}

addEventListener("focus", () => { if (S.screen === "settings" && !S.working && S.draft) draftChanged(); });
if (window.__TAURI__) addEventListener("contextmenu", (e) => { if (!e.target.closest("input,.select")) e.preventDefault(); });
start();

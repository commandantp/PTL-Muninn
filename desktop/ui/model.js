"use strict";
/* What the window knows and does. The same steps as the Mac app (AppModel.swift):
   no import logic here, only questions to the engine and what it answers. */

const S = {
  screen: "starting", working: false, busy: "",
  error: null, detailsOpen: false,
  drives: [], volumes: [], refused: [], settings: {}, dataDir: "",
  scan: null, plan: null, room: null, safe: null, result: null, before: null,
  readDone: 0, readTotal: 0, learning: false, learningFolder: "", progress: {},
  note: "", homeNote: "", homeNoteFolder: "", overview: null, emptyOpen: false, doneProject: null,
  mode: "clean_import", options: {}, skipLearning: false, runIsOfPlan: false,
  daysOpen: false, dayFiles: new Set(), failuresOpen: false,
  whereChoice: "", projects: [], projectsRoot: "", search: "", picked: null,
  project: { word: "", month: "", day: 0, values: {}, shown: null, from: "home", forImport: false },
  draft: null, shown: null, tour: false, firstSetup: false, setupStep: 1, folded: new Set(), returnTo: "home", settingsError: "",
};
let runRequest = null;
const CARD_SCREENS = ["card", "question", "pick", "done"];
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const call = (...args) => bridge.call(...args);

/* ---- small helpers ---- */

const driveOf = (role) => S.drives.find((d) => d.role === role) || null;
const driveName = () => driveLabel(driveOf("working")?.name || S.plan?.dest_volume?.name || lastPart(S.plan?.dest_root));
const backupName = () => driveLabel(driveOf("backup")?.name);
const toBackup = () => S.options.to === "backup";
const targetName = () => (toBackup() && driveOf("backup") ? backupName() : driveName());
const need = () => S.plan?.needs?.[0] || {};
const unfinishedRun = () => (S.plan?.needs || []).find((n) => n.type === "unfinished_run") || null;
const reason = (code) => (S.safe?.why || []).find((w) => w.code === code)?.count || 0;
const lacksCardCopy = () => reason("no_second_copy") > 0;
const quickLook = () => S.safe?.counts?.quick_look || 0;
const offersCompare = () => quickLook() > 0 && (S.safe.places || []).some((p) => p.role === "working" && p.connected);
const cardHasNew = () => {
  const s = S.plan?.summary || {};
  return !(!s.files_to_copy && !s.blocked && !s.old_left_out);
};
const offersProject = () => Boolean(S.settings.folders?.project_folders && driveOf("working")?.connected);

function show(screen) { S.screen = screen; render(); }

function fail(error) {
  console.error(error);
  S.error = { code: error.code || "", message: error.message || String(error), details: error.details || {} };
  S.detailsOpen = false;
  show("failure");
}

/* One small request at a time; the button that was clicked stays lit until the answer. */
async function request(tag, work) {
  if (S.working) return;
  Object.assign(S, { working: true, busy: tag, homeNote: "", homeNoteFolder: "", doneProject: null });
  render();
  try { await work(); } catch (error) { fail(error); }
  Object.assign(S, { working: false, busy: "" });
  render();
}

/* ---- start ---- */

async function start() {
  render();
  try {
    await bridge.start();
    await windows.start();
    watchTheCard();
    watchHome();
    await refresh();
  } catch (error) { fail(error); }
}

async function refresh() {
  try {
    const hello = await call("hello");
    S.dataDir = hello.data_dir;
    if (!store.get("welcomeSeen")) return show("welcome");
    if (hello.problems.length) {
      await loadSettings();
      Object.assign(S, { returnTo: "welcome", firstSetup: true, setupStep: 1, folded: new Set(["takes"]) });
      return show("settings");
    }
    S.settings = (await call("get_settings")).settings;
    S.drives = (await call("drives")).drives;
    await lookForCard();
  } catch (error) { fail(error); }
}

function tourSetup() {
  clearTimeout(previewTimer);
  previewTurn++;
  S.tour = true;
  show("welcome");
}

function endTour() {
  Object.assign(S, { tour: false, firstSetup: false, screen: "settings" });
  draftChanged();
}

function finishWelcome() {
  if (S.tour) {
    Object.assign(S, { firstSetup: true, setupStep: 1, folded: new Set(["takes"]), screen: "settings" });
    return draftChanged();
  }
  store.set("welcomeSeen", "yes");
  request("start", refresh);
}

/* ---- settings ---- */

function openSettings() {
  if (S.screen === "settings") return;
  const from = S.screen;
  request("settings", async () => {
    await loadSettings();
    Object.assign(S, { returnTo: from, firstSetup: false, folded: new Set(["names", "folders", "takes"]) });
    show("settings");
  });
}

async function loadSettings() {
  const got = await call("get_settings");
  S.settings = got.settings;
  S.dataDir = got.data_dir;
  const cards = new Set((await call("sources")).sources.map((s) => s.root));
  // Without the cards. A second disk inside the computer can be a working drive too.
  S.volumes = (await call("drives")).volumes.filter((v) => !cards.has(v.mount_point));
  await windows.load();
  S.draft = draftOf(S.settings);
  S.settingsError = "";
  S.shown = await call("preview", { patch: S.draft, place: t("example.project") });
}

/* Only what the screen lets a person change, in the shape of the settings. */
function draftOf(s) {
  const pick = (from, keys) => Object.fromEntries(keys.map((k) => [k, structuredClone(from?.[k])]).filter(([, v]) => v !== undefined));
  const drive = (d) => ({ name: d?.name || "", uuid: d?.uuid || "", path: d?.path || "" });
  return {
    working_drive: drive(s.working_drive), backup_drive: drive(s.backup_drive),
    import: pick(s.import, ["backup_card", "backup_layout", "old_photos", "ask_where", "project_photos"]),
    picks: pick(s.picks, ["stars_min", "color_labels", "lightroom_flag", "protected_in_camera"]),
    folders: pick(s.folders, ["inbox", "to_cull", "to_import", "videos_inbox", "to_organize", "day_folder", "project_folders",
      "month_folder", "lightroom", "project_videos", "project_extra", "project_words", "card_backups", "card_backup_folder"]),
    names: pick(s.names, ["rename_photos", "photo", "rename_videos", "video", "keep_clip_xml"]),
    video_cameras: pick(s.video_cameras, ["mode"]),
  };
}

let previewTimer = 0, previewTurn = 0;
function draftChanged() {
  S.settingsError = "";
  clearTimeout(previewTimer);
  const turn = ++previewTurn;
  previewTimer = setTimeout(async () => {
    try {
      const answer = await call("preview", { patch: S.draft, place: t("example.project") });
      if (turn === previewTurn) { S.shown = answer; render(); }
    } catch (error) { console.error(error); }
  }, 250);
  render();
}

// Draw the examples the engine returned, including only folders below the day.
// An invalid pattern may temporarily leave the preview without a layout.
function previewFolders(layout) {
  const parts = path => (path || "").split(/[\\/]/).filter(Boolean);
  const pick = parts(layout?.pick);
  function belowDay(path) {
    const all = parts(path), day = all.indexOf(layout?.day_folder);
    return day < 0 ? [] : all.slice(day + 1, -1);
  }
  const main = belowDay(layout?.video), action = belowDay(layout?.action_video);
  let same = 0;
  while (same < action.length && main[same] === action[same]) same++;
  const cameras = main.map(name => ({ name, hint: "camera" }));
  for (const name of action.slice(same)) cameras.push({ name, hint: main.length ? "camera_other" : "action" });
  return { month: pick.length > 3 ? pick.at(-2) : "", cameras };
}

function invalidSection(key) {
  return (S.shown?.issues || []).some(({ field }) => {
    if (key === "names") return field.startsWith("names.") && field !== "names.keep_clip_xml";
    if (key === "takes") return field.startsWith("picks.") || field === "import.old_photos" ||
      field === "names.keep_clip_xml";
    return field.startsWith("folders.") || field.startsWith("video_cameras") || field === "import.project_photos";
  });
}

const issueOf = (field) => (S.shown?.issues || []).find((i) => i.field === field) || null;
const driveEmpty = (d) => !d.name && !d.uuid && !d.path;
const shownDrive = (role) => (S.shown?.drives || []).find((d) => d.role === role) || null;
const workingAway = () => !driveEmpty(S.draft.working_drive) && shownDrive("working") && !shownDrive("working").connected;
const canSave = () => S.shown && !S.shown.issues.length && !(S.firstSetup && !S.tour && workingAway());
const drivesChosen = () => S.shown && !driveEmpty(S.draft.working_drive) && (S.tour || !workingAway())
  && !issueOf("working_drive") && !issueOf("backup_drive");

function saveSettings() {
  clearTimeout(previewTimer);
  previewTurn += 1;
  request("save", async () => {
    try {
      S.settings = (await call("set_settings", { patch: S.draft })).settings;
      await call("bind_drives");
      if (!await windows.save()) return;
    } catch (error) {
      if (error.code !== "config") throw error;
      S.settingsError = failureSentence(error.code, error.details);
      return;
    }
    S.tour = S.firstSetup = false;
    if (S.returnTo === "card" || S.returnTo === "question" || S.returnTo === "pick") {
      Object.assign(S, { options: {}, mode: "clean_import" });
      await showCard();
    } else if (S.returnTo === "done" || S.returnTo === "stopped") {
      S.drives = (await call("drives")).drives;
      S.safe = await call("safe_to_format", { scan_id: S.scan.scan_id });
      show(S.returnTo);
    } else await refresh();
  });
}

function closeSettings() {
  if (S.firstSetup && S.setupStep === 2) { S.setupStep = 1; return render(); }
  clearTimeout(previewTimer);
  previewTurn += 1;
  if (S.firstSetup) return show("welcome");
  if (S.returnTo === "home") return request("back", showHome);
  show(S.returnTo);
}

/* ---- the card ---- */

async function lookForCard() {
  const answer = await call("sources");
  S.refused = answer.refused || [];
  if (answer.sources[0]) await read(answer.sources[0].root);
  else await showHome();
}

let checking = false;
async function leaveIfCardGone() {
  const shown = S.screen === "settings" || S.tour ? S.returnTo : S.screen === "project" ? S.project.from : S.screen;
  const id = S.scan?.scan_id;
  if (checking || !CARD_SCREENS.includes(shown) || S.working || S.learning || !id) return;
  checking = true;
  try {
    const answer = await call("source_present", { scan_id: id });
    // The answer took a moment: only if the same card is still shown and nothing began.
    if (answer.present !== false || S.scan?.scan_id !== id || S.working || S.learning) return;
    if (S.screen === "settings" || S.tour) { if (CARD_SCREENS.includes(S.returnTo)) S.returnTo = "home"; }
    else if (S.screen === "project") S.project.from = "home";
    else if (CARD_SCREENS.includes(S.screen)) { S.before = null; await showHome(); }
  } catch { /* asked again in a moment */ } finally { checking = false; }
}

async function watchTheCard() {
  for (;;) { await pause(1500); await leaveIfCardGone(); }
}

/* With no card in: look for one, and count the inbox and the drives again now and then. */
async function watchHome() {
  for (let tick = 1; ; tick += 1) {
    await pause(2500);
    const idle = () => S.screen === "home" && !S.working;
    if (["card", "done"].includes(S.screen)) await refreshDrives();
    if (!idle()) continue;
    try {
      const answer = await call("sources");
      if (!idle()) continue;
      S.refused = answer.refused || [];
      if (answer.sources[0]) { await read(answer.sources[0].root); continue; }
      const drives = (await call("drives")).drives;
      if (!idle()) continue;
      let changed = JSON.stringify(drives) !== JSON.stringify(S.drives);
      S.drives = drives;
      if (tick % 4 === 0 || changed) {
        const now = await call("overview", { look: false });
        if (!idle()) continue;
        if (JSON.stringify(now.inbox) !== JSON.stringify(S.overview?.inbox)
            || JSON.stringify(now.videos_inbox) !== JSON.stringify(S.overview?.videos_inbox)) {
          await loadOverview();
          changed = true;
        }
      }
      if (changed && idle()) render();
    } catch { /* asked again in a moment */ }
  }
}

async function refreshDrives() {
  if (S.working || S.learning) return;
  const screen = S.screen, id = S.scan?.scan_id;
  try {
    const found = (await call("drives")).drives;
    if (S.screen !== screen || S.working
        || JSON.stringify(found.map((d) => [d.role, d.connected])) === JSON.stringify(S.drives.map((d) => [d.role, d.connected]))) return;
    const safe = await call("safe_to_format", { scan_id: id });
    if (S.screen !== screen || S.working || S.scan?.scan_id !== id) return;
    S.drives = found;
    S.safe = safe;
    render();
  } catch { /* asked again in a moment */ }
}

async function loadOverview() {
  try { S.overview = await call("overview", { look: true }); } catch (error) { console.error(error); }
}

async function showHome() {
  Object.assign(S, { homeNote: "", homeNoteFolder: "" });
  await loadOverview();
  show("home");
}

async function read(root) {
  Object.assign(S, { before: null, readDone: 0, readTotal: 0, note: "", homeNote: "", homeNoteFolder: "", learning: false });
  show("reading");
  try {
    S.scan = await call("scan", { root }, (e) => { S.readDone = e.done; S.readTotal = e.total; render(); });
    Object.assign(S, { mode: "clean_import", options: {}, skipLearning: false });
    await showCard();
  } catch (error) {
    if (error.code !== "source_gone") return fail(error);
    // Pulled out while it was being read; a card that is still in and cannot be read says why.
    let still = false;
    try { still = (await call("sources")).sources.some((s) => s.root === root); } catch { /* gone */ }
    if (still) fail(error); else await showHome();
  }
}

const planOptions = () => ({ ...S.options, ...(S.skipLearning ? { skip_learning: true } : {}) });

async function makePlan() {
  S.plan = await call("plan", { scan_id: S.scan.scan_id, options: { ...planOptions(), mode: S.mode } });
}

async function showCard() {
  await makePlan();
  S.drives = (await call("drives")).drives;
  try { S.room = await call("room", { scan_id: S.scan.scan_id, options: planOptions() }); } catch { S.room = null; }
  S.safe = await call("safe_to_format", { scan_id: S.scan.scan_id });
  show(need().type === "learn_drive" ? "question" : "card");
}

async function learn() {
  if (S.learning || S.working) return;
  Object.assign(S, { learning: true, learningFolder: "", readDone: 0, readTotal: 0 });
  show("reading");
  try {
    await call("learn", {}, (e) => {
      const inner = e.total > 0 ? e.done / e.total : 0;
      S.readTotal = 1000;
      S.readDone = Math.round((e.folders_done + (e.step === "metadata" ? 0.5 : 0) + inner / 2) / Math.max(e.folders_total, 1) * 1000);
      S.learningFolder = e.folder;
      render();
    });
    S.learning = false;
    await showCard();
  } catch (error) { S.learning = false; fail(error); }
}

function skipLearn() { S.skipLearning = true; request("skip", showCard); }

/* ---- questions ---- */

function choose(mode) {
  Object.assign(S, { mode, options: {}, daysOpen: false, dayFiles: new Set(), note: "" });
  advance(mode);
}
function answer(options, tag) { Object.assign(S.options, options); advance(tag); }
const advance = (tag) => request(tag, goOn);

async function goOn() {
  await makePlan();
  if (S.plan.ready) return run();
  if (need().type === "where") S.whereChoice = need().choice || "";
  show("question");
}

function backToCard() {
  Object.assign(S, { before: null, options: {}, mode: "clean_import" });
  request("back", showCard);
}

function askPick() {
  request("another", async () => {
    const got = await call("projects");
    Object.assign(S, { projects: got.projects, projectsRoot: got.root, search: "", picked: got.projects[0] || null, note: "" });
    show("pick");
  });
}

async function pickFolder() {
  let path;
  try { path = await bridge.chooseFolder(S.projectsRoot); } catch (error) { return fail(error); }
  if (!path) return;
  S.note = "";
  request("folder", async () => {
    try {
      const got = (await call("projects", { folder: path })).projects[0];
      if (!S.projects.some((p) => p.folder === got.folder)) S.projects.unshift(got);
      Object.assign(S, { search: "", picked: got });
    } catch (error) {
      if (error.code !== "config") throw error;
      S.note = t("pick.refused", { drive: driveName() });
    }
  });
}

/* ---- the inbox ---- */

function askClear() { request("clear", async () => { await loadOverview(); show("clear"); }); }
function clearRest() {
  request("clear", async () => {
    const out = await call("clear_rest");
    await showHome();
    S.homeNote = t("home.cleared", { n: out.moved, folder: whole(lastPart(out.to)) });
  });
}
function markProjectDone(row) {
  request("done:" + row.folder, async () => {
    await call("project_done", { folder: row.folder, done: true });
    await loadOverview();
    S.doneProject = row;
    ravenNod = true;
  });
}
function undoProjectDone() {
  const row = S.doneProject;
  request("undo", async () => { await call("project_done", { folder: row.folder, done: false }); await loadOverview(); });
}

/* ---- a new project folder ---- */

function askProject(forImport = false) {
  const from = S.screen;
  request(forImport ? "new" : "project", async () => {
    const shown = await call("project_folder");
    S.project = { word: "", month: shown.month, day: shown.day, shown, from, forImport,
      values: Object.fromEntries((shown.words || []).map((w) => [w.name, w.value])) };
    show("project");
  });
}
const projectAsk = () => ({ project: S.project.word, month: S.project.month, day: S.project.day, words: S.project.values });
let projectTimer = 0, projectTurn = 0;
function projectChanged() {
  clearTimeout(projectTimer);
  const turn = ++projectTurn;
  projectTimer = setTimeout(async () => {
    let got;
    try { got = await call("project_folder", projectAsk()); } catch {
      // A day the new month does not have: the engine then says which day it takes.
      try { got = await call("project_folder", { ...projectAsk(), day: 0 }); } catch { return; }
    }
    if (turn !== projectTurn) return;
    S.project.shown = got;
    S.project.day = got.day;
    render();
  }, 200);
}
function createProject() {
  clearTimeout(projectTimer);
  projectTurn += 1;
  request("create", async () => {
    const ask = projectAsk();
    try {
      const made = await call("project_folder", { ...ask, create: true });
      if (S.project.forImport && S.project.from === "question") {
        S.options.into = made.name;
        return await goOn();
      }
      await leaveProject();
      S.homeNote = t("home.project_made", { folder: whole(lastPart(made.name)) });
      S.homeNoteFolder = made.name;
    } catch (error) {
      if (error.code !== "destination_exists") throw error;
      S.project.shown = await call("project_folder", ask);
    }
  });
}
function backFromProject() { clearTimeout(projectTimer); projectTurn += 1; request("back", leaveProject); }
async function leaveProject() {
  if (CARD_SCREENS.includes(S.project.from)) show(S.project.from); else await showHome();
}
function openOnWorking(path) {
  const root = S.overview?.working?.root || S.project.shown?.root;
  if (root) openFolder({ root, path });
}
function openFolder(folder) { Promise.resolve(bridge.openPath(folder.root, folder.path)).catch((e) => console.error(e)); }

/* ---- the backup drive, and room ---- */

function shortWays(drive, importing) {
  let keys = [];
  if (drive.role === "working" && importing) keys = [["clean_import", "import"], ["field_backup", "backup"]];
  else if (drive.role === "backup" && S.settings.import?.backup_card !== "never") keys = [["card_copy", "copy"], ["import_copy", "import_copy"]];
  return keys.filter(([way]) => drive.ways?.[way] && !drive.ways[way].fits)
    .map(([way, key]) => t("card.room.short." + key, { drive: driveLabel(drive.name), needed: bytes(drive.ways[way].needed), free: bytes(drive.free) }));
}

function copyCard() {
  if (S.screen === "done" && !toBackup()) S.before = S.result;
  Object.assign(S, { mode: "field_backup", options: { to: "backup" }, note: "" });
  advance("card_copy");
}

async function compare() {
  if (S.working) return;
  const back = S.screen, id = S.scan.scan_id;
  Object.assign(S, { progress: {}, note: "" });
  show("comparing");
  const goBack = async () => {
    try { S.safe = await call("safe_to_format", { scan_id: id }); S.drives = (await call("drives")).drives; } catch { /* as it was */ }
    show(back);
  };
  try {
    const out = await call("confirm_copies", { scan_id: id }, (e) => { S.progress = e; render(); }, (n) => { runRequest = n; });
    if (out.different > 0) {
      Object.assign(S, { before: null, mode: "clean_import", options: {} });
      await showCard();
      S.note = t("compare.different", { n: out.different, drive: driveName() });
    } else {
      await goBack();
      if (out.confirmed > 0) S.note = t("compare.same", { n: out.confirmed, drive: driveName() });
    }
    render();
  } catch (error) {
    if (error.code === "cancelled") await goBack();
    else if (error.code === "source_gone") { S.before = null; await showHome(); }
    else if (error.code === "destination_gone") { await goBack(); S.note = t("stop.destination_gone", { drive: driveName() }); render(); }
    else fail(error);
  } finally { runRequest = null; }
}

/* ---- running ---- */

// A resumed session may belong to a different plan.
function runKinds() {
  if (!S.runIsOfPlan) return [];
  const suffix = S.mode === "field_backup" ? "" : "_new";
  return ["photo", "video"].map(kind => ({
    kind, count: S.plan.summary[kind + "s" + suffix],
  })).filter(item => item.count > 0);
}

function run() { S.runIsOfPlan = true; return carryOut("run", { plan_id: S.plan.plan_id }); }

function resume(session) {
  request("resume", async () => {
    S.runIsOfPlan = false;
    const waiting = (await call("unfinished")).unfinished.find((r) => r.id === session);
    if (waiting?.to === "backup") Object.assign(S, { mode: "field_backup", options: { to: "backup" } });
    await carryOut("resume", { session });
  });
}

async function carryOut(method, params) {
  Object.assign(S, { progress: {}, failuresOpen: false, homeNote: "", homeNoteFolder: "", note: "" });
  show("running");
  try {
    S.result = await call(method, params, (e) => { if (e.phase !== "finished") { S.progress = e; render(); } }, (id) => { runRequest = id; });
  } finally { runRequest = null; }
  if (!["completed", "completed_with_errors"].includes(S.result.state)) return show("stopped");
  S.safe = await call("safe_to_format", { scan_id: S.scan.scan_id });
  const copy = S.result.card_copy;
  // "Always": the card is copied to the backup drive right after, with no click.
  if (copy?.wanted === "always" && copy.connected && lacksCardCopy() && await startCardCopy()) return;
  S.drives = (await call("drives")).drives;
  show("done");
}

async function startCardCopy() {
  const held = { mode: S.mode, options: S.options, plan: S.plan };
  const outcome = S.result;
  Object.assign(S, { mode: "field_backup", options: { to: "backup" } });
  await makePlan();
  if (!S.plan.ready) { Object.assign(S, held); return false; }
  S.before = outcome;
  await run();
  return true;
}

function cancelRun() { if (runRequest !== null) bridge.cancel(runRequest); }

function giveUp(session) {
  request("drop", async () => { await call("abandon", { session }); await read(S.scan.source.root); });
}

function ejectCard() {
  request("eject", async () => {
    try { await bridge.eject(S.scan.source.root); ravenEjected = true; } catch (error) {
      console.error(error);
      let present = true;
      try { present = (await call("source_present", { scan_id: S.scan.scan_id })).present; } catch { /* still shown */ }
      if (present) { S.note = t("failure.ui.eject"); return; }
    }
    S.before = null;
    S.note = "";
    await showHome();
  });
}

const startOver = () => request("again", refresh);

function startNewHistory() {
  return request("new_history", async () => {
    await call("new_history");
    await refresh();
  });
}

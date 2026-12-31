"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const model = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/model.js"), "utf8"), model);

test("history recovery requires explicit permission from the engine", () => {
  const words = vm.createContext({ window: {}, navigator: { languages: ["en"] } });
  for (const script of ["strings", "words"])
    vm.runInContext(fs.readFileSync(path.join(__dirname, "../ui/" + script + ".js"), "utf8"), words);
  words.STRINGS = words.window.STRINGS;
  for (const details of [undefined, {}, { can_start_new: false }, { can_start_new: "false" }]) {
    assert.equal(words.canStartNewHistory("history", details), false);
    assert.equal(words.failureSentence("history", details), words.STRINGS["failure.ui.history_wait"].en);
  }
  const allowed = { can_start_new: true };
  assert.equal(words.canStartNewHistory("config", allowed), false);
  assert.equal(words.canStartNewHistory("history", allowed), true);
  assert.equal(words.failureSentence("history", allowed), words.STRINGS["failure.ui.history"].en);
});

test("only the camera folders returned by the engine are shown", () => {
  const paths = { day_folder: "Today", video: "Inbox/Today/Sony/A.MOV",
    action_video: "Inbox/Today/GoPro/B.MOV", pick: "Inbox/Marked/December/A.JPG" };
  const names = () => Array.from(model.previewFolders(paths).cameras, c => c.name);
  assert.deepEqual(names(), ["Sony", "GoPro"]);
  assert.equal(model.previewFolders(paths).month, "December");
  paths.video = "Inbox/Today/A.MOV";
  assert.deepEqual(names(), ["GoPro"]);
  assert.equal(model.previewFolders(paths).cameras[0].hint, "action");
  paths.action_video = "Inbox/Today/B.MOV";
  assert.deepEqual(names(), []);
  assert.equal(model.previewFolders(null).cameras.length, 0);
});

test("a validation issue reveals the section containing its field", () => {
  for (const [field, section] of Object.entries({
    "names.photo": "names", "names.keep_clip_xml": "takes", "video_cameras.mode": "folders",
    "import.old_photos": "takes", "import.project_photos": "folders", "folders.project_extra.0": "folders",
  })) {
    model.field = field;
    vm.runInContext("S.shown = { issues: [{ field }] }", model);
    assert.deepEqual(["names", "takes", "folders"].filter(model.invalidSection), [section]);
  }
});

test("transfer counts distinguish new files, the full card and a resumed session", () => {
  vm.runInContext("S.runIsOfPlan = true; S.plan = { summary: { photos: 8, photos_new: 3, videos: 1, videos_new: 0 } }", model);
  const counts = () => Object.fromEntries(model.runKinds().map(({ kind, count }) => [kind, count]));
  assert.deepEqual(counts(), { photo: 3 });
  vm.runInContext("S.mode = 'field_backup'", model);
  assert.deepEqual(counts(), { photo: 8, video: 1 });
  vm.runInContext("S.runIsOfPlan = false; S.plan = null", model);
  assert.deepEqual(counts(), {});
});

"use strict";
/* What is said, in the chosen language: sentences, numbers, sizes, days. */

const LANGUAGES = [["en", "English", "en-GB"], ["fr", "Français", "fr-FR"], ["es", "Español", "es-ES"],
  ["de", "Deutsch", "de-DE"], ["ja", "日本語", "ja-JP"], ["zh-Hans", "简体中文", "zh-CN"],
  ["pt-BR", "Português (Brasil)", "pt-BR"]];

const store = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* asked again next time */ } },
};

function systemLanguage() {
  for (const tag of navigator.languages || []) {
    const low = tag.toLowerCase();
    if (low.startsWith("zh")) { if (/hant|tw|hk|mo/.test(low)) continue; return "zh-Hans"; }
    if (low.startsWith("pt")) return "pt-BR";
    const found = LANGUAGES.find(([code]) => low.split("-")[0] === code);
    if (found) return found[0];
  }
  return "en";
}

let language = LANGUAGES.some(([c]) => c === store.get("language")) ? store.get("language") : systemLanguage();
const locale = () => LANGUAGES.find(([c]) => c === language)[2];
const hasKey = (key) => Object.hasOwn(STRINGS, key);

function pluralForm(n) {
  if (language === "ja" || language === "zh-Hans") return "other";
  if (language === "fr" || language === "pt-BR") return n === 0 || n === 1 ? "one" : "other";
  return n === 1 ? "one" : "other";
}

const number = (n) => (n || 0).toLocaleString(locale());

function t(key, args = {}) {
  if (!hasKey(key)) return key;
  const form = STRINGS[key][language] ?? STRINGS[key].en;
  const text = typeof form === "string" ? form : form[pluralForm(args.n || 0)] ?? form.other;
  // A word between braces that is not given stays as it is: {yyyy} is shown to the person.
  return text.replace(/\{([^{}]+)\}/g, (all, name) =>
    Object.hasOwn(args, name) ? (typeof args[name] === "number" ? number(args[name]) : String(args[name])) : all);
}

function bytes(n) {
  const units = ["byte", "kilobyte", "megabyte", "gigabyte", "terabyte"];
  let i = 0;
  n = n || 0;
  while (n >= 999.5 && i < units.length - 1) { n /= 1000; i += 1; }
  return n.toLocaleString(locale(), { style: "unit", unit: units[i], unitDisplay: "short",
    maximumFractionDigits: i > 2 ? 2 : i > 1 ? 1 : 0 });
}

/* "GEKO 1-1" stays in one piece at the end of a line. */
const whole = (name) => String(name || "").replace(/ /g, "\u00a0").replace(/-/g, "\u2011");
const lastPart = (path) => String(path || "").split(/[\\/]/).filter(Boolean).pop() || String(path || "");
const driveLabel = (name) => whole(/[\\/]/.test(name || "") ? lastPart(name) : name);
const readable = (path) => whole(path).replace(/[\\/]/g, " / ");

function day(iso) {
  const m = /^(\d{4})-(\d\d)-(\d\d)/.exec(iso || "");
  return m ? new Date(Date.UTC(+m[1], m[2] - 1, +m[3])).toLocaleDateString(locale(),
    { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : iso || "";
}
const days = (from, to) => !from ? "" : !to || from.slice(0, 10) === to.slice(0, 10) ? day(from)
  : t("dates.from_to", { from: day(from), to: day(to) });
/* A moment the engine noted, as a day of this computer; "" for today. */
function pastDay(iso) {
  const at = new Date(iso);
  if (Number.isNaN(+at) || at.toDateString() === new Date().toDateString()) return "";
  return at.toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric" });
}
const monthName = (ym) => new Date(Date.UTC(+ym.slice(0, 4), ym.slice(5, 7) - 1, 1))
  .toLocaleDateString(locale(), { month: "long", year: "numeric", timeZone: "UTC" });

const listed = (parts) => new Intl.ListFormat(locale(), { type: "conjunction" }).format(parts);
function counted(photos, videos, files = 0) {
  const parts = [];
  if (photos > 0) parts.push(t("count.photos", { n: photos }));
  if (videos > 0) parts.push(t("count.videos", { n: videos }));
  return parts.length ? listed(parts) : t("count.files", { n: files });
}
function sentence(text) {
  text = String(text || "").trim();
  return !text ? "" : text[0].toUpperCase() + text.slice(1) + (/[.!?]$/.test(text) ? "" : ".");
}

/* ---- failures: a code of the engine, said in the chosen language ---- */

const REASONS = { working_unset: "settings.drive.needed", folder_exists: "project.taken",
  same_drive: "issue.same_drive", path: "issue.path", pattern: "issue.pattern" };
const CODES = { no_card: "failure.ui.source_gone" };

function canStartNewHistory(code, details) {
  return code === "history" && details?.can_start_new === true;
}

function failureSentence(code, details) {
  details = details || {};
  if (code === "history")
    return t(canStartNewHistory(code, details) ? "failure.ui.history" : "failure.ui.history_wait");
  if (code === "not_permitted")
    return t(details.path ? "failure.ui.not_permitted" : "failure.ui.not_permitted_any", { folder: details.path || "" });
  const why = details.ui_reason || "";
  if (/^[a-z_]+$/.test(why)) {
    const key = REASONS[why] || "failure.ui." + why;
    if (hasKey(key)) return t(key);
  }
  const first = (details.issues || [])[0];
  if (first && hasKey("issue." + first.code)) return t("issue." + first.code);
  const key = CODES[code] || "failure.ui." + code;
  return t(hasKey(key) ? key : "failure.ui.unknown");
}

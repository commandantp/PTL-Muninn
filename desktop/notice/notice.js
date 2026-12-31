// The foot of each page, and a sign in the title when a page has too much on it.
const words = document.documentElement.lang === "fr" ? "PTL Muninn pour Windows et Linux" : "PTL Muninn for Windows and Linux";
document.querySelectorAll("section:not(.couv)").forEach((page, i) => {
  const last = page.lastElementChild.getBoundingClientRect().bottom, room = page.getBoundingClientRect().bottom - 60;
  if (last > room) document.title = "TOO LONG, page " + (i + 2);
  const foot = document.createElement("footer");
  for (const text of [words, i + 2]) foot.append(Object.assign(document.createElement("span"), { textContent: text }));
  page.append(foot);
});

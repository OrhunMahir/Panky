// Keeps the page up to date while others work, and says so when something is for this person.
let seen = Number(document.body.dataset.seen);
let late = false; // the page still has to be loaded again

function tell({ name, action, about, note, href }) {
  const link = document.createElement("a");
  link.className = "news";
  link.href = href;
  for (const [tag, text] of [["strong", `${name}: ${action}`], ["span", about], ["q", note]]) {
    if (!text) continue;
    link.append(Object.assign(document.createElement(tag), { textContent: text }));
  }
  document.querySelector(".all-news").append(link);
  setTimeout(() => link.remove(), 15000);
}

async function update() {
  if (window.updateList) return updateList();
  const main = document.querySelector("main[data-live]");
  if (!main) return;
  late = main.contains(document.activeElement) && document.activeElement.matches("input");
  if (late) return; // not while somebody is typing
  const answer = await fetch(location.href).catch(() => null);
  const page = answer?.ok && new DOMParser().parseFromString(await answer.text(), "text/html");
  if (page) main.replaceChildren(...page.querySelector("main").childNodes);
}

document.addEventListener("new-invoices", update);

async function look() {
  const answer = await fetch(`/news/${seen}`).catch(() => null);
  if (answer?.ok) {
    const found = await answer.json();
    const changed = found.seen !== seen;
    seen = found.seen;
    found.news.forEach(tell);
    if (changed || late) await update();
  }
  setTimeout(look, 1500);
}
setTimeout(look, 1500);

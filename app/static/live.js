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

function bounce(number) {
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
    number.animate([{ scale: 1.3 }, { scale: 1 }], { duration: 500, easing: "cubic-bezier(0.2, 0.8, 0.2, 1)" });
}

// The bar next to the invoices: its parts grow and shrink to the new numbers.
window.moveBar = (page) => {
  const now = page.querySelectorAll(".side a");
  document.querySelectorAll(".side a").forEach((part, place) => {
    part.hidden = now[place].hidden;
    part.style.flexGrow = now[place].style.flexGrow;
    const [number, count] = [part.querySelector("b"), now[place].querySelector("b").textContent];
    if (number.textContent === count) return;
    number.textContent = count;
    bounce(number);
  });
};

async function update() {
  if (window.updateList) return updateList();
  const main = document.querySelector("main[data-live]");
  if (!main) return;
  late = main.contains(document.activeElement) && document.activeElement.matches("input");
  if (late) return; // not while somebody is typing
  const answer = await fetch(location.href).catch(() => null);
  const page = answer?.ok && new DOMParser().parseFromString(await answer.text(), "text/html");
  if (!page) return;
  moveBar(page);
  const before = [...main.querySelectorAll(".part b")].map((number) => number.textContent);
  main.replaceChildren(...page.querySelector("main").childNodes);
  main.querySelectorAll(".part b").forEach((number, place) => number.textContent !== before[place] && bounce(number));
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

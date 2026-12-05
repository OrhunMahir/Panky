// Opens the chosen invoice next to the list. On a small screen the links open the invoice itself.
const preview = document.querySelector(".preview");
const filter = document.querySelector(".filter");
const findRows = () => [...document.querySelectorAll(".rows a")];
let rows = findRows();
const [previous, next] = ["previous", "next"].map((id) => document.getElementById(id));
let current = -1;
let opened = ""; // the invoice in the preview
let searches = 0;
let soonShown, soonLoaded;
const sheets = new Map(); // the invoices loaded so far: the chosen one, and hidden ones around it

function select(place) {
  const row = rows[place];
  rows[current]?.removeAttribute("aria-current");
  row.setAttribute("aria-current", "true");
  // The browser outlines the row that was clicked: the arrow keys take that along.
  if (document.activeElement.matches(".rows a")) row.focus({ preventScroll: true });
  row.scrollIntoView({ block: "nearest" });
  current = place;
  document.getElementById("place").textContent = `${place + 1} / ${rows.length}`;
  previous.disabled = place === 0;
  next.disabled = place === rows.length - 1;
  history.replaceState(null, "", `#${row.id}`);
}

function load(row) {
  if (sheets.has(row.id)) return;
  const sheet = document.createElement("iframe");
  sheet.title = preview.dataset.title;
  sheet.src = `${row.href}?pane`;
  preview.append(sheet);
  sheets.set(row.id, sheet);
}

function drop(id) {
  sheets.get(id)?.remove();
  sheets.delete(id);
}

// Every invoice has its own frame, so that one that loads late can't appear in the place of another.
function show(place) {
  const row = rows[place];
  if (!row) return;
  clearTimeout(soonShown);
  clearTimeout(soonLoaded);
  const inside = document.activeElement.matches(".preview iframe");
  select(place);
  opened = row.id;
  load(row);
  for (const [id, sheet] of sheets) sheet.classList.toggle("open", id === opened);
  // Who pressed the key inside the invoice can go on there, once there is something to press it in.
  if (inside && sheets.get(opened).contentDocument?.querySelector(".pages")) sheets.get(opened).focus();
  // The next ones are loaded before they are asked for, but not those that are only passed by.
  const near = [...rows.slice(place, place + 5), ...rows.slice(Math.max(0, place - 2), place)];
  soonLoaded = setTimeout(() => {
    for (const id of [...sheets.keys()]) if (!near.some((other) => other.id === id)) drop(id);
    near.forEach(load);
  }, 80);
}

// Also called from inside the invoice, when an arrow key is pressed there.
window.step = (by) => {
  document.body.classList.add("keys"); // the row under the resting mouse must not look chosen
  show(current + by);
};
document.addEventListener("pointermove", () => document.body.classList.remove("keys"));

// Called from inside the invoice once the worker has decided on it: it leaves the list, and the next one opens.
window.decided = async () => {
  const after = (rows[current + 1] ?? rows[current - 1])?.id;
  const before = opened;
  opened = "";
  await updateList();
  clearTimeout(soonShown);
  drop(before); // it would still ask for a decision
  show(Math.max(0, rows.findIndex((row) => row.id === after)));
};

document.querySelector(".list").addEventListener("click", (event) => {
  const place = rows.indexOf(event.target.closest(".rows a"));
  if (place < 0 || !preview.offsetWidth || event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  show(place);
});

// The list follows every letter that is typed, and what others decide in the meantime.
if (filter) window.updateList = async (typed = false) => {
  if (typed) clearTimeout(soonShown);
  const search = ++searches;
  const address = `${location.pathname}?${new URLSearchParams(new FormData(filter))}`;
  const answer = await fetch(address).catch(() => null);
  const page = answer?.ok && (await answer.text());
  if (!page || search !== searches) return; // another letter was typed since
  const all = new DOMParser().parseFromString(page, "text/html");
  const found = all.querySelector(".filter");
  moveBar(all);
  if (filter.why && found.why) filter.why.innerHTML = found.why.innerHTML; // the numbers changed
  while (filter.nextSibling) filter.nextSibling.remove();
  while (found.nextSibling) filter.parentNode.append(found.nextSibling);
  rows = findRows();
  current = -1;
  history.replaceState(null, "", address);
  document.getElementById("place").textContent = rows.length;
  previous.disabled = true;
  next.disabled = !rows.length;
  if (!preview.offsetWidth) return;
  const still = rows.findIndex((row) => row.id === opened);
  if (still >= 0) return select(still);
  if (!typed && opened) return; // somebody may still be looking at it
  // The first invoice found is opened once the typing stops.
  if (rows.length) soonShown = setTimeout(show, 400, 0);
  else {
    opened = "";
    [...sheets.keys()].forEach(drop);
  }
};
filter?.addEventListener("input", (event) => event.target.name === "find" && updateList(true));
filter?.addEventListener("submit", (event) => event.preventDefault());

previous.addEventListener("click", () => step(-1));
next.addEventListener("click", () => step(1));
document.addEventListener("keydown", (event) => {
  const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
  if (!by || !preview.offsetWidth || event.target.matches("input, select, textarea")) return;
  event.preventDefault();
  step(by);
});
if (preview.offsetWidth) show(Math.max(0, rows.findIndex((row) => `#${row.id}` === location.hash)));

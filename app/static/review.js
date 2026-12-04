// Opens the chosen invoice next to the list. On a small screen the links open the invoice itself.
const preview = document.querySelector(".preview");
const filter = document.querySelector(".filter");
const findRows = () => [...document.querySelectorAll(".rows a")];
let rows = findRows();
const [previous, next] = ["previous", "next"].map((id) => document.getElementById(id));
let current = -1;
let opened = ""; // the invoice in the preview
let searches = 0;
let soonShown;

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

function show(place) {
  const row = rows[place];
  if (!row) return;
  clearTimeout(soonShown);
  select(place);
  opened = row.id;
  // replace() keeps every invoice looked at out of the browser's history: Back leaves the list.
  preview.contentWindow.location.replace(`${row.href}?pane`);
  // The server starts to draw an invoice when it is asked for it: the next two are ready in time.
  for (const soon of rows.slice(place + 1, place + 3)) fetch(`${soon.href}?pane`, { priority: "low" });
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
  opened = "";
  await updateList();
  clearTimeout(soonShown);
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
    preview.contentWindow.location.replace("about:blank");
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

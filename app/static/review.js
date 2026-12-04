// Opens the chosen invoice next to the list. On a small screen the links open the invoice itself.
const preview = document.querySelector(".preview");
const rows = [...document.querySelectorAll(".rows a")];
const [previous, next] = ["previous", "next"].map((id) => document.getElementById(id));
let current = -1;

function show(place) {
  const row = rows[place];
  if (!row) return;
  rows[current]?.removeAttribute("aria-current");
  row.setAttribute("aria-current", "true");
  row.scrollIntoView({ block: "nearest" });
  current = place;
  document.getElementById("place").textContent = `${place + 1} / ${rows.length}`;
  previous.disabled = place === 0;
  next.disabled = place === rows.length - 1;
  // replace() keeps every invoice looked at out of the browser's history: Back leaves the list.
  preview.contentWindow.location.replace(`${row.href}?pane`);
  history.replaceState(null, "", `#${row.id}`);
  // The server starts to draw an invoice when it is asked for it: the next two are ready in time.
  for (const soon of rows.slice(place + 1, place + 3)) fetch(`${soon.href}?pane`, { priority: "low" });
}

// Also called from inside the invoice, when an arrow key is pressed there.
window.step = (by) => show(current + by);

// Called from inside the invoice once the worker has decided on it: load the list again without it.
window.decided = () => {
  const after = rows[current + 1] ?? rows[current - 1];
  history.replaceState(null, "", after ? `#${after.id}` : location.pathname + location.search);
  location.reload();
};

rows.forEach((row, place) =>
  row.addEventListener("click", (event) => {
    if (!preview.offsetWidth || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    show(place);
  }),
);
previous.addEventListener("click", () => step(-1));
next.addEventListener("click", () => step(1));
document.addEventListener("keydown", (event) => {
  const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
  if (!by || !preview.offsetWidth || event.target.matches("input, select, textarea")) return;
  event.preventDefault();
  step(by);
});
if (preview.offsetWidth) show(Math.max(0, rows.findIndex((row) => `#${row.id}` === location.hash)));

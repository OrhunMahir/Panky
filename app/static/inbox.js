// Opens the chosen invoice next to the list. On a small screen the links open the invoice itself.
const preview = document.querySelector(".preview");
const rows = [...document.querySelectorAll(".rows a")];

function open(row) {
  rows.forEach((other) => other.removeAttribute("aria-current"));
  row.setAttribute("aria-current", "true");
  // replace() keeps the previews out of the browser's history, so Back leaves the inbox.
  preview.contentWindow.location.replace(`${row.href}?pane`);
}

for (const [place, row] of rows.entries()) {
  row.addEventListener("click", (event) => {
    if (!preview.offsetWidth || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    open(row);
  });
  row.addEventListener("keydown", (event) => {
    const next = rows[place + { ArrowDown: 1, ArrowUp: -1 }[event.key]];
    if (!next || !preview.offsetWidth) return;
    event.preventDefault();
    next.focus();
    open(next);
  });
}
if (rows.length && preview.offsetWidth) open(rows[0]);

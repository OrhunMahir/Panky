// Highlights on the invoice what a reason or a field is about, and pins the reason next to it.
const pages = [...document.querySelectorAll(".page")];
const buttons = [...document.querySelectorAll("[data-fields]")];
const pane = document.body.classList.contains("pane"); // next to the inbox, under a fixed decision
let marks = {};

function pin(reason, places) {
  const note = document.createElement("p");
  note.className = "note";
  note.append(...[...reason.childNodes].map((node) => node.cloneNode(true)));
  if (!places.length) {
    note.classList.add("loose");
    pages[0].append(note);
    return;
  }
  // Next to the first place, but clear of the others: the note must not cover what it is about.
  const { page, corners } = places[0];
  const xs = corners.map((corner) => corner[0]);
  const ys = places
    .filter((place) => place.page === page && Math.abs(place.corners[0][1] - corners[0][1]) < 0.1)
    .flatMap((place) => place.corners.map((corner) => corner[1]));
  const above = Math.max(...ys) > 0.85;
  note.classList.toggle("above", above);
  if (above) note.style.bottom = `calc(${(1 - Math.min(...ys)) * 100}% + 0.8rem)`;
  else note.style.top = `calc(${Math.max(...ys) * 100}% + 0.8rem)`;
  // On the right half it hangs from its right edge, so that it stays on the page.
  note.classList.toggle("right", Math.min(...xs) > 0.5);
  if (Math.min(...xs) > 0.5) note.style.right = `${(1 - Math.max(...xs)) * 100}%`;
  else note.style.left = `${Math.min(...xs) * 100}%`;
  pages[page].append(note);
}

function press(button, scroll = true) {
  buttons.forEach((other) => other.setAttribute("aria-pressed", other === button));
  document.querySelectorAll(".page polygon, .note").forEach((old) => old.remove());
  const places = button.dataset.fields.split(" ").map((field) => marks[field]).filter(Boolean);
  for (const { page, corners } of places) {
    const shape = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
    shape.setAttribute("points", corners.map((corner) => corner.join(",")).join(" "));
    pages[page].querySelector("svg").append(shape);
  }
  if ("reason" in button.dataset) pin(button, places);
  if (places.length && scroll) {
    const box = pages[places[0].page].getBoundingClientRect();
    const top = box.top + places[0].corners[0][1] * box.height;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const covered = document.querySelector(pane ? ".decision" : ".band").offsetHeight;
    if (top < covered + 40 || top > innerHeight - 160)
      scrollTo({
        top: scrollY + top - covered - (innerHeight - covered) / 3,
        behavior: calm ? "auto" : "smooth",
      });
  }
}

// The pages have to be loaded first: until then their height, and so the place to scroll to, is wrong.
const loaded = pages.map((page) => page.querySelector("img").decode().catch(() => {}));
const answer = fetch(document.querySelector(".pages").dataset.marks).then((response) => response.json());
Promise.all([answer, ...loaded])
  .then(([found]) => {
    marks = found;
    for (const button of buttons) {
      // What cannot be found on the page must not look as if it could be shown.
      const known = button.dataset.fields.split(" ").some((field) => marks[field]);
      button.disabled = !known && !("reason" in button.dataset);
      button.addEventListener("click", () => press(button));
    }
    const first = buttons.find((button) => "reason" in button.dataset);
    if (first) press(first, pane || innerWidth > 900);
  });

document.addEventListener("keydown", (event) => {
  if (event.altKey || event.metaKey || event.ctrlKey) return;
  if (event.key === "ArrowRight") document.getElementById("next")?.click();
  if (event.key === "ArrowLeft") document.getElementById("previous")?.click();
});

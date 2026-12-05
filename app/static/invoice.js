// Highlights on the invoice what a reason or a field is about, and pins the reason next to it.
const pages = [...document.querySelectorAll(".page")];
const buttons = [...document.querySelectorAll("[data-fields]")];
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
  drawLine();
  if (places.length && scroll) {
    const box = pages[places[0].page].getBoundingClientRect();
    const top = box.top + places[0].corners[0][1] * box.height;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const covered = document.querySelector(".band")?.offsetHeight ?? 0;
    if (top < covered + 40 || top > innerHeight - 160)
      scrollTo({
        top: scrollY + top - covered - (innerHeight - covered) / 3,
        behavior: calm ? "auto" : "smooth",
      });
  }
}

// On a wide screen, a line leads from what is pressed to its place on the invoice.
const wire = document.createElementNS("http://www.w3.org/2000/svg", "svg");
const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
wire.setAttribute("class", "wire");
wire.append(line);
document.body.append(wire);
function drawLine() {
  const from = document.querySelector('.decision [aria-pressed="true"]')?.getBoundingClientRect();
  const to = document.querySelector(".page polygon")?.getBoundingClientRect();
  const covered = document.querySelector(".band")?.offsetHeight ?? 0;
  const seen = ({ top, bottom }) => top > covered && bottom < innerHeight;
  const drawn = from && to && innerWidth > 760 && seen(from) && seen(to);
  wire.toggleAttribute("hidden", !drawn);
  if (!drawn) return;
  // From a value in the left column, it runs under the value next to it.
  const half = from.right < document.querySelector(".decision").getBoundingClientRect().right - 60;
  const [x, y] = half ? [from.left, from.bottom + 4] : [from.right + 2, from.top + from.height / 2];
  const [x2, y2] = [to.left - 3, to.top + to.height / 2];
  const edge = document.querySelector(".pages").getBoundingClientRect().left + 14;
  line.setAttribute("d", `M${x} ${y}H${edge}L${Math.max(edge, x2 - 14)} ${y2}H${x2}`);
}
addEventListener("scroll", drawLine, { passive: true, capture: true });
addEventListener("resize", drawLine);
new ResizeObserver(drawLine).observe(document.querySelector(".decision"));

// Where things are on the page depends on its language, as a translated line has another length.
const findMarks = () =>
  fetch(document.querySelector(".pages").dataset.marks + new URL(pages[0].querySelector("img").src).search)
    .then((response) => response.json());

// The pages have to be loaded first: until then their height, and so the place to scroll to, is wrong.
const loaded = pages.map((page) => page.querySelector("img").decode().catch(() => {}));
Promise.all([findMarks(), ...loaded])
  .then(([found]) => {
    marks = found;
    for (const button of buttons) {
      // What cannot be found on the page must not look as if it could be shown.
      const known = button.dataset.fields.split(" ").some((field) => marks[field]);
      button.disabled = !known && !("reason" in button.dataset);
      button.addEventListener("click", () => press(button));
    }
    const reason = buttons.find((button) => "reason" in button.dataset);
    const first = reason ?? (innerWidth > 760 && buttons.find((button) => !button.disabled));
    if (first) press(first, reason && innerWidth > 760);
  });

document.addEventListener("keydown", (event) => {
  const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
  if (!by || event.altKey || event.metaKey || event.ctrlKey) return;
  if (event.target.matches("input, textarea")) return;
  if (parent !== window) parent.step?.(by); // next to the list
  else document.getElementById(by > 0 ? "next" : "previous")?.click();
});

// The invoice in the worker's language, or as it was printed.
const original = document.getElementById("original");
original?.addEventListener("click", async () => {
  const images = pages.map((page) => page.querySelector("img"));
  const translated = images[0].src.includes("to=");
  for (const image of images)
    image.src = translated ? image.src.split("&")[0] : `${image.src}&to=${original.dataset.lang}`;
  [original.textContent, original.dataset.other] = [original.dataset.other, original.textContent];
  marks = await findMarks();
  const pressed = buttons.find((button) => button.getAttribute("aria-pressed") === "true");
  if (pressed) press(pressed, false);
});
// A new invoice is shown as printed until its translation is ready.
if (original && "late" in original.dataset) {
  const ready = pages.map((page) => {
    const image = new Image();
    image.src = `${page.querySelector("img").src}&to=${original.dataset.lang}`;
    return image.decode();
  });
  let chosen = false;
  original.addEventListener("click", () => (chosen = true), { once: true });
  Promise.all(ready).then(() => chosen || original.click(), () => {}); // not translated: it stays as printed
}

// The email: what the worker writes is kept until the browser tab is closed.
const email = document.querySelector(".email");
if (email) {
  const shown = () => email.querySelector(".draft:not([hidden])");
  const key = (box) => `${email.dataset.id} ${box.name}`;
  for (const box of email.querySelectorAll("input:not([type=radio]), textarea")) {
    box.value = sessionStorage.getItem(key(box)) ?? box.value;
    box.addEventListener("input", () => sessionStorage.setItem(key(box), box.value));
  }
  email.addEventListener("submit", (event) => event.preventDefault());
  email.addEventListener("change", (event) => {
    if (event.target.name !== "draft") return;
    for (const draft of email.querySelectorAll(".draft")) draft.hidden = draft.lang !== event.target.value;
  });
  email.querySelector("a").addEventListener("click", (event) => {
    const [subject, text] = [shown().querySelector("input").value, shown().querySelector("textarea").value];
    const body = encodeURIComponent(text.replace(/\r?\n/g, "\r\n"));
    event.currentTarget.href = `mailto:?subject=${encodeURIComponent(subject)}&body=${body}`;
  });
  const copy = document.getElementById("copy");
  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(shown().querySelector("textarea").value);
    copy.textContent = copy.dataset.done;
  });
}

// The worker has the last word. Overruling the decision asks for the reason first.
const lastWord = document.querySelector(".last-word");
if (parent !== window && !parent.decided) document.querySelectorAll(".email, .last-word").forEach((form) => form.remove()); // the trick page
const note = lastWord?.elements.note;
let asking; // the button that needs a reason or a question first
note?.addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  event.preventDefault();
  lastWord.requestSubmit(asking);
});
lastWord?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.submitter;
  const { question } = button.dataset;
  if (question && (asking !== button || !note.value.trim())) {
    asking = button;
    note.parentElement.hidden = false;
    note.previousElementSibling.textContent = question;
    note.focus();
    return;
  }
  const body = JSON.stringify({ disposition: button.value, note: question ? note.value : "" });
  const answer = await fetch(lastWord.dataset.action, { method: "POST", body }).catch(() => null);
  if (!answer?.ok) lastWord.querySelector("output").textContent = lastWord.dataset.failed;
  else if (parent !== window && parent.decided) parent.decided();
  else location.href = lastWord.dataset.next;
});

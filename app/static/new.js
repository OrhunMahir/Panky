// Reads the invoices that are dropped anywhere on the page, one after the other.
const box = document.querySelector(".new");
const picker = box.querySelector("input");
const list = box.querySelector("ul");
const waiting = [];
let reading = false;

function add(files) {
  for (const file of files) {
    const row = document.createElement("li");
    row.append(file.name, Object.assign(document.createElement("b"), { textContent: box.dataset.waiting }));
    list.append(row);
    waiting.push({ file, row });
  }
  if (!reading) readAll();
}

async function readAll() {
  reading = true;
  let last;
  let count = 0;
  for (let next; (next = waiting.shift()); count++) last = await read(next);
  reading = false;
  if (count === 1 && last) location.href = last; // a single invoice is shown at once
}

async function read({ file, row }) {
  const state = row.lastChild;
  const start = Date.now();
  const tick = () => (state.textContent = `${box.dataset.reading} ${Math.round((Date.now() - start) / 1000)} s`);
  tick();
  state.ariaHidden = "true"; // the seconds are not read out
  const clock = setInterval(tick, 1000);
  const answer = await fetch("/new", { method: "POST", body: file })
    .then((response) => response.ok && response.json())
    .catch(() => null);
  clearInterval(clock);
  const result = Object.assign(document.createElement("b"), {
    textContent: answer ? (answer.problem ?? answer.verdict) : box.dataset.failed,
  });
  state.replaceWith(result);
  if (!answer?.href) return;
  row.className = answer.pile;
  const link = Object.assign(document.createElement("a"), { href: answer.href, textContent: answer.vendor });
  row.firstChild.replaceWith(link);
  return answer.href;
}

const files = (event) => event.dataTransfer.types.includes("Files");
addEventListener("dragover", (event) => {
  if (!files(event)) return;
  event.preventDefault();
  box.classList.add("over");
});
addEventListener("dragleave", (event) => event.relatedTarget || box.classList.remove("over"));
addEventListener("drop", (event) => {
  if (!files(event)) return;
  event.preventDefault();
  box.classList.remove("over");
  add(event.dataTransfer.files);
});
picker.addEventListener("change", () => {
  add(picker.files);
  picker.value = ""; // so that the same file can be chosen again
});

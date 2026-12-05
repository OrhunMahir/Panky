// Sends the invoices that are dropped anywhere on the page, and shows how far the reading is.
const box = document.querySelector(".new");
const picker = box.querySelector("input");
const list = box.querySelector("ul");
const progress = box.querySelector(".progress");
let sending = 0;
let total = 0; // how many files this page has sent
let asking = false;
let done = -1;
let lost = []; // files that did not reach the server

function send(files) {
  const batch = Date.now();
  const left = [...files];
  if (!left.length) return;
  total = sending ? total + left.length : left.length;
  sending += left.length;
  done = 0;
  lost = [];
  if (!asking) follow();
  const sendNext = async () => {
    for (let file; (file = left.shift()); sending--) {
      const address = `/new?${new URLSearchParams({ name: file.name, batch })}`;
      const answer = await fetch(address, { method: "POST", body: file }).catch(() => null);
      if (!answer?.ok) lost.push({ file: file.name, verdict: box.dataset.failed });
    }
  };
  for (let n = 0; n < 4; n++) sendNext();
}

function show(rows) {
  const items = rows.map(({ file, vendor, verdict, href, pile }) => {
    const row = document.createElement("li");
    row.className = pile ?? "";
    row.append(
      href ? Object.assign(document.createElement("a"), { href, textContent: vendor }) : file,
      Object.assign(document.createElement("b"), { textContent: verdict }),
    );
    return row;
  });
  list.replaceChildren(...items);
}

async function follow() {
  asking = true;
  const answer = await fetch(`/new?sent=${sending ? total : 0}`).catch(() => null);
  const now = answer?.ok && (await answer.json());
  if (now) {
    const working = sending > 0 || now.read < now.rows.length;
    if (!working && done < 0) return (asking = false); // all was read before this page was opened
    progress.hidden = false;
    progress.firstChild.max = now.count;
    progress.firstChild.value = now.read;
    progress.lastChild.textContent = now.text;
    if (now.read !== done) {
      document.dispatchEvent(new Event("new-invoices"));
      done = now.read;
    }
    show([...lost, ...now.rows.filter((row) => row.state !== "waiting").reverse()]);
    if (!working) {
      asking = false;
      if (total === 1 && now.rows.length === 1 && now.rows[0].href) location.href = now.rows[0].href; // a single one is shown at once
      return;
    }
  }
  setTimeout(follow, 1500);
}

// The files that were dropped, also those in folders.
async function inside(entry) {
  if (entry.isFile) return [await new Promise((found, failed) => entry.file(found, failed))];
  const reader = entry.createReader();
  const files = [];
  for (;;) {
    const part = await new Promise((found, failed) => reader.readEntries(found, failed)); // 100 at most
    if (!part.length) return files;
    for (const each of part) files.push(...(await inside(each)));
  }
}

const hasFiles = (event) => event.dataTransfer.types.includes("Files");
addEventListener("dragover", (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  box.classList.add("over");
});
addEventListener("dragleave", (event) => event.relatedTarget || box.classList.remove("over"));
addEventListener("drop", async (event) => {
  if (!hasFiles(event)) return;
  event.preventDefault();
  box.classList.remove("over");
  const { files, items } = event.dataTransfer;
  const entries = [...items].map((item) => item.webkitGetAsEntry?.());
  if (!entries.some((entry) => entry?.isDirectory)) return send(files);
  const found = (await Promise.all(entries.filter(Boolean).map(inside))).flat();
  send(found.filter((file) => /\.(pdf|jpe?g|png)$/i.test(file.name)));
});
picker.addEventListener("change", () => {
  send(picker.files);
  picker.value = ""; // so that the same file can be chosen again
});
follow();

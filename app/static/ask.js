// Asks Apertus about the invoices and lists what was found.
const form = document.querySelector(".ask form");
const answer = document.querySelector(".answer");
const button = form.querySelector("button");
const make = (tag, text, more) => Object.assign(document.createElement(tag), { textContent: text, ...more });

form.question.addEventListener("input", () => {
  if (!form.question.value) answer.hidden = true; // the chart is shown again
});
for (const example of document.querySelectorAll(".examples button"))
  example.addEventListener("click", () => {
    form.question.value = example.textContent;
    form.requestSubmit();
  });

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  button.disabled = true;
  answer.hidden = false;
  answer.replaceChildren(make("h2", form.dataset.thinking));
  const found = await fetch("/ask", { method: "POST", body: form.question.value })
    .then((response) => response.ok && response.json())
    .catch(() => null);
  button.disabled = false;
  if (!found?.text) return answer.replaceChildren(make("h2", form.dataset.failed));
  const labels = make("p", "");
  labels.append(...found.labels.map((label) => make("span", label)));
  const list = make("ul", "");
  for (const { href, name, amount, note } of found.rows) {
    const row = href ? make("a", "", { href }) : make("div", "");
    row.append(make("span", name), make("span", amount), make("span", note));
    const item = make("li", "");
    item.append(row);
    list.append(item);
  }
  answer.replaceChildren(make("h2", found.text), ...(found.labels.length ? [labels] : []), list);
});

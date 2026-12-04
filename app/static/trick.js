// Sends the invoice with the chosen trick, shows it while it is checked, then shows the decision.
const form = document.querySelector("form");
const preview = document.querySelector(".preview");
const answer = document.querySelector("output");
const button = form.querySelector("button");

const look = (path) => preview.contentWindow.location.replace(path);
const post = (path, body) =>
  fetch(path, { method: "POST", body: JSON.stringify(body) }).then((response) => {
    if (!response.ok) throw new Error(response.status);
    return response.json();
  });

function update() {
  form.text.hidden = !["order", "hidden"].includes(form.trick.value);
}

form.addEventListener("change", (event) => {
  update();
  if (event.target.name === "invoice") look(`/invoice/${form.invoice.value}?pane`);
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const asked = Object.fromEntries(new FormData(form));
  button.disabled = true;
  try {
    answer.textContent = "Changing the invoice…";
    const sent = await post("/trick", asked);
    if (sent.problem) return (answer.textContent = sent.problem);
    look(`/trick/${sent.id}`);
    const start = Date.now();
    const clock = setInterval(() => {
      answer.textContent = `Apertus is reading it… ${Math.round((Date.now() - start) / 1000)} s`;
    }, 250);
    const checked = await post(`/trick/${sent.id}/check`).finally(() => clearInterval(clock));
    answer.textContent = checked.problem ?? checked.outcome;
    if (checked.id) look(`/invoice/${checked.id}?pane`);
  } catch {
    answer.textContent = "That did not work. Please send it again.";
  } finally {
    button.disabled = false;
  }
});

update();
look(`/invoice/${form.invoice.value}?pane`);

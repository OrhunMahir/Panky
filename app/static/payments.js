// The page is updated while it is open, so the clicks are caught for all of it.
const send = (data) =>
  fetch("/payments", { method: "POST", body: JSON.stringify(data) })
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null);

document.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const button = form.querySelector("button");
  button.disabled = true;
  const answer = await send({ account: form.elements.account.value });
  if (answer?.name) return location.reload();
  form.querySelector("output").textContent = answer?.problem ?? form.dataset.failed;
  button.disabled = false;
});
document.addEventListener("input", (event) => {
  event.target.form.querySelector("output").textContent = "";
});

document.addEventListener("click", async (event) => {
  const { approve, back, sure } = event.target.dataset;
  if (!approve && !back) return;
  // Undoing a file that the bank has would pay its invoices twice, so it takes a second click.
  if (sure && event.target.textContent !== sure) event.target.textContent = sure;
  else if (await send(approve ? { approve } : { back })) location.reload();
});

const send = (data) =>
  fetch("/payments", { method: "POST", body: JSON.stringify(data) })
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null);

const form = document.getElementById("pay");
form?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  const answer = await send({ account: form.elements.account.value });
  if (answer?.name) {
    // The page shows the new file, and downloads it.
    location.hash = answer.name;
    location.reload();
    return;
  }
  form.querySelector("output").textContent = answer?.problem ?? form.dataset.failed;
  button.disabled = false;
});

const made = location.hash.slice(1);
if (made) {
  history.replaceState(null, "", location.pathname);
  document.querySelector(`a[href="/payments/${CSS.escape(made)}.xml"]`)?.click();
}

// Undoing a file that the bank has would pay its invoices twice, so it takes a second click.
for (const button of document.querySelectorAll("[data-back]"))
  button.addEventListener("click", async () => {
    if (button.textContent !== button.dataset.sure) button.textContent = button.dataset.sure;
    else if (await send({ back: button.dataset.back })) location.reload();
  });
form?.addEventListener("input", () => (form.querySelector("output").textContent = ""));

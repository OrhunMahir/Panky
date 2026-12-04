// Shows the invoices found under the search field, with every letter that is typed.
const field = document.querySelector("[name=find]");
const found = document.querySelector(".found");
let searches = 0;

field.addEventListener("input", async () => {
  const search = ++searches;
  if (!field.value.trim()) return found.replaceChildren();
  const address = `/invoices?${new URLSearchParams({ find: field.value })}`;
  const answer = await fetch(address).catch(() => null);
  const page = answer?.ok && (await answer.text());
  if (!page || search !== searches) return; // another letter was typed since
  const list = new DOMParser().parseFromString(page, "text/html");
  for (const row of list.querySelectorAll(".rows a")) row.href = `${address}#${row.id}`;
  found.replaceChildren(list.querySelector(".empty") ?? list.querySelector(".rows"));
  found.scrollTop = 0;
});

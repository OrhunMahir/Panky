"""Shows every dev invoice with a mistake, to check by eye: writes eval/cache/failures.html.

    uv run python eval/failures.py PREDICTIONS.csv

Dev only: holdout and test invoices are never looked at one by one.
"""

import base64
import io
import sys
from html import escape
from pathlib import Path

import pypdfium2 as pdfium

from evaluation.common import EVAL_DIR, ground_truths, invoice_pdf, read_table, split_ids
from evaluation.errors import mismatches
from utils.metric import SubmissionReader

NAMES = {
    "payment.iban": "IBAN",
    "payment.reference": "Payment reference",
    "total": "Total",
    "currency": "Currency",
    "issuer.name": "Vendor name",
    "issuer.uid": "UID",
    "number": "Invoice number",
    "issued_on": "Invoice date",
    "due_on": "Due date",
    "subtotal": "Subtotal (without VAT)",
}
PAGE = """<!doctype html><meta charset=utf-8><title>Invoices we get wrong</title>
<style>
body{font:17px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1500px;padding:24px;color:#1c2430}
section{display:grid;grid-template-columns:430px 1fr;gap:28px;border-top:1px solid #ccd3dc;padding:28px 0}
aside{position:sticky;top:24px;align-self:start}
h2{font-size:18px;margin:0 0 12px}
table{border-collapse:collapse;width:100%}
td,th{text-align:left;padding:6px 10px 6px 0;vertical-align:top;overflow-wrap:anywhere}
td:nth-child(2){color:#14713d;font-weight:600}td:nth-child(3){color:#b3261e;font-weight:600}
label{display:block;padding:5px 0;cursor:pointer}
img{width:100%;border:1px solid #ccd3dc;margin-bottom:12px}
textarea{width:100%;height:110px;font:14px monospace}
</style>
<h1>COUNT invoices we get wrong</h1>
<p>Find the green value on each invoice and pick what you see. Your picks are saved in this browser
and collected at the bottom of the page.</p>
BODY
<h2>Your answers</h2><textarea readonly></textarea>
<script>
const radios = [...document.querySelectorAll("input")], key = "failures";
const saved = JSON.parse(localStorage.getItem(key) || "{}");
radios.forEach(r => { r.checked = saved[r.name] === r.value; r.onchange = show });
function show() {
  const picked = radios.filter(r => r.checked);
  localStorage.setItem(key, JSON.stringify(Object.fromEntries(picked.map(r => [r.name, r.value]))));
  document.querySelector("textarea").value = picked.map(r => r.name + ": " + r.value).join("\\n");
}
show();
</script>"""
CHOICES = (
    "The correct value is easy to read",
    "It is there, but hard to read",
    "It is covered or not on the page",
    "The invoice shows something else",
)


def pictures(invoice_id: str) -> str:
    tags = []
    for page in pdfium.PdfDocument(invoice_pdf(invoice_id)):
        buffer = io.BytesIO()
        scale = 1500 / page.get_width()
        page.render(scale=scale).to_pil().convert("RGB").save(buffer, "JPEG", quality=75)
        data = base64.b64encode(buffer.getvalue()).decode()
        tags.append(f"<img src='data:image/jpeg;base64,{data}'>")
    return "".join(tags)


def main() -> None:
    dev = split_ids("dev")
    predictions = {
        p.id: p for p in SubmissionReader.read_predictions(read_table(Path(sys.argv[1])))
    }
    found = []
    for truth in ground_truths():
        if truth.id not in dev:
            continue
        predicted = predictions.get(truth.id)
        wrong = mismatches(truth.extraction, predicted and predicted.extraction)
        wrong = [
            (NAMES.get(f, f.split(".")[-1].replace("_", " ").capitalize()), a, b)
            for f, a, b in wrong
        ]
        decided = predicted.disposition if predicted else None
        wrong_decision = decided is not truth.disposition
        if wrong_decision:
            wrong.insert(0, ("Decision", truth.disposition.value, decided and decided.value))
        if wrong:
            found.append((not wrong_decision, wrong[0][0], truth.id, wrong))

    sections = []
    for number, (_, _, invoice_id, wrong) in enumerate(sorted(found, key=lambda f: f[:3]), 1):
        rows = "".join(
            f"<tr><td>{name}<td>{escape(str(a))}<td>{'nothing' if b is None else escape(str(b))}"
            for name, a, b in wrong
        )
        picks = "".join(
            f"<label><input type=radio name={invoice_id} value='{choice}'> {choice}</label>"
            for choice in CHOICES
        )
        sections.append(
            f"<section><aside><h2>{number}. {invoice_id}</h2>"
            f"<table><tr><th><th>Correct<th>We read{rows}</table><br>{picks}</aside>"
            f"<div>{pictures(invoice_id)}</div></section>"
        )
    target = EVAL_DIR / "cache" / "failures.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    page = PAGE.replace("COUNT", str(len(found))).replace("BODY", "".join(sections))
    target.write_text(page, encoding="utf-8")
    print(f"{len(found)} invoices: {target}")


if __name__ == "__main__":
    main()

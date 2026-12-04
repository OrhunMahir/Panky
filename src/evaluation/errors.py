"""Lists what went wrong on dev, invoice by invoice: the error analysis behind every change.

    uv run python -m evaluation.errors PREDICTIONS.csv [--field total] [--limit 40]

Dev only: the holdout is read as aggregate numbers, never invoice by invoice. Values are
compared exactly as the scorer compares them, so every line here costs points on Kaggle.
"""

import argparse
from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from utils.constants import ExtractionScoringField
from utils.metric import Scorer, SubmissionReader
from utils.models import InvoiceExtraction

from .common import ground_truths, invoice_format, read_table, split_ids


def mismatches(truth: InvoiceExtraction, predicted: InvoiceExtraction | None) -> list[tuple]:
    """(field, true value, predicted value) for every scored field or address part that is wrong."""
    truth = Scorer._normalize_extraction(truth)
    predicted = Scorer._normalize_extraction(predicted or InvoiceExtraction())
    wrong = []
    for field in ExtractionScoringField:
        true_value = Scorer._read_field(truth, field)
        predicted_value = Scorer._read_field(predicted, field)
        if isinstance(true_value, BaseModel):  # the address: one line per wrong part
            for part in type(true_value).model_fields:
                a, b = getattr(true_value, part), getattr(predicted_value, part)
                if not Scorer._match_values(a, b):
                    wrong.append((f"{field.value}.{part}", a, b))
        elif not Scorer._match_values(true_value, predicted_value):
            wrong.append((field.value, true_value, predicted_value))
    return wrong


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--field", help="only this field, e.g. total or issuer.address.zip")
    parser.add_argument("--limit", type=int, default=40, help="rows to print; the counts cover all")
    arguments = parser.parse_args()

    names = [f.value for f in ExtractionScoringField] + [
        f"issuer.address.{part}" for part in ("street", "house_number", "zip", "city", "country")
    ]
    if arguments.field and not any(name.startswith(arguments.field) for name in names):
        raise SystemExit(f"No field starts with {arguments.field!r}. Fields: {', '.join(names)}")

    dev = split_ids("dev")
    truths = {truth.id: truth for truth in ground_truths() if truth.id in dev}
    every = SubmissionReader.read_predictions(read_table(arguments.predictions))
    predictions = {p.id: p for p in every if p.id in dev}
    skipped = len(every) - len(predictions)

    rows, per_field, per_format, decisions = [], Counter(), Counter(), Counter()
    for invoice_id in sorted(truths):
        truth, prediction = truths[invoice_id], predictions.get(invoice_id)
        form = invoice_format(invoice_id)
        for field, a, b in mismatches(truth.extraction, prediction and prediction.extraction):
            if arguments.field and not field.startswith(arguments.field):
                continue
            rows.append((invoice_id, form, field, a, b))
            per_field[field] += 1
            per_format[form] += 1
        decided = prediction.disposition if prediction else None
        if decided is not truth.disposition:
            label = "false pay" if truth.disposition.value == "not_pay" else "false refusal"
            decisions[label] += 1
            rows.append((invoice_id, form, "disposition", truth.disposition.value, decided))

    print(f"Dev errors in {arguments.predictions} ({len(truths)} dev invoices):\n")
    print("| Invoice | Format | Field | Truth | Predicted |\n|---|---|---|---|---|")
    for invoice_id, form, field, a, b in rows[: arguments.limit]:
        b = b.value if hasattr(b, "value") else b
        print(f"| {invoice_id} | {form} | {field} | {a} | {b} |")
    if len(rows) > arguments.limit:
        print(f"\n... {len(rows) - arguments.limit} more rows (raise --limit).")
    print(f"\nWrong per field: {dict(per_field.most_common())}")
    print(f"Wrong fields per format: {dict(per_format)}")
    print(f"Decisions: {dict(decisions) or 'all right'}")
    if skipped:
        print(f"Ignored {skipped} predictions outside dev (holdout invoices are never listed).")


if __name__ == "__main__":
    main()

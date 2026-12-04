"""Scores predictions per language and per format: writes eval/score_tables.md.

    uv run python eval/score_tables.py train_submission.csv

Uses Kaggle's own scorer and the labels of eval/labels.csv. The holdout is only shown as totals.
"""

import sys
from pathlib import Path

from evaluation.common import EVAL_DIR, ground_truths, read_table, split_ids
from utils.constants import Disposition
from utils.metric import Scorer, SubmissionReader

HEADER = "| {} | Invoices | Extraction | Decision | Product | Wrongly paid | Wrongly refused |"


def row(name: str, truths: list, predictions: dict) -> str:
    found = [predictions[truth.id] for truth in truths if truth.id in predictions]
    run = Scorer.run(truths, found)
    paid = {p.id for p in found if p.disposition is Disposition.PAY}
    false_pays = sum(t.disposition is Disposition.NOT_PAY and t.id in paid for t in truths)
    false_refusals = sum(t.disposition is Disposition.PAY and t.id not in paid for t in truths)
    return (
        f"| {name} | {len(truths)} | {run.extraction_score:.3f} | {run.classification_score:.3f} "
        f"| {run.leaderboard_score:.3f} | {false_pays} | {false_refusals} |"
    )


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    table = read_table(Path(sys.argv[1]))
    predictions = {p.id: p for p in SubmissionReader.read_predictions(table)}
    labels = read_table(EVAL_DIR / "labels.csv").set_index("id")
    lines = ["# Scores per language and format", ""]
    for split in ("holdout", "dev"):
        ids = split_ids(split)
        truths = [truth for truth in ground_truths() if truth.id in ids]
        lines += [f"## {split.capitalize()}", ""]
        for column in ("language", "format"):
            lines += [
                HEADER.format(column.capitalize()),
                "|---|---|---|---|---|---|---|",
            ]
            for value in sorted(set(labels[column])):
                group = [truth for truth in truths if labels.loc[truth.id, column] == value]
                if group:
                    lines.append(row(value, group, predictions))
            lines += [row("**All**", truths, predictions), ""]
    text = "\n".join(lines)
    (EVAL_DIR / "score_tables.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()

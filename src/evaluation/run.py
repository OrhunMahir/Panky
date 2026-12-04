"""Scores predictions on a split, appends the row to eval/runs.csv and prints the results table.

    uv run python -m evaluation.run PREDICTIONS.csv --split dev|holdout --change "what changed"
        [--seconds TOTAL_RUN_SECONDS] [--no-log]

Scores with utils.metric, the code Kaggle uses. Every invoice of the split is scored: one the
file does not answer scores 0, as on Kaggle.
"""

import argparse
import csv
import getpass
import hashlib
import json
import os
import random
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from utils.constants import Disposition
from utils.metric import Scorer, SubmissionReader

from .common import EVAL_DIR, SPLITS, ground_truths, invoice_format, read_table, split_ids

RUNS_FILE = EVAL_DIR / "runs.csv"
COLUMNS = [
    "timestamp",
    "who",
    "commit",
    "llm_name",
    "change",
    "split",
    "n",
    "extraction",
    "decision",
    "product",
    "false_pays",
    "false_refusals",
    "sec_per_invoice",
    "predictions_sha256",
    "per_field_json",
    "per_format_json",
    "kaggle_public",
]


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _commit() -> str:
    commit = _git("rev-parse", "--short", "HEAD") or "no-git"
    return commit + ("-dirty" if _git("status", "--porcelain", "--untracked-files=no") else "")


def score(predictions_path: Path, split: str) -> dict:
    """The run-log row for a predictions file on a split, without who/when/change."""
    ids = split_ids(split)
    truths = [truth for truth in ground_truths() if truth.id in ids]
    if not truths:
        raise SystemExit(f"The {split} split holds no invoices: check eval/holdout_ids.txt.")
    predictions = [
        prediction
        for prediction in SubmissionReader.read_predictions(read_table(predictions_path))
        if prediction.id in ids
    ]
    run = Scorer.run(truths, predictions)
    by_id = {prediction.id: prediction for prediction in predictions}

    field_totals: dict[str, float] = defaultdict(float)
    by_format: dict[str, list] = defaultdict(list)
    false_pays = false_refusals = 0
    samples: list[tuple[float, Disposition, bool]] = []
    for truth in truths:
        prediction = by_id.get(truth.id)
        extraction_score = Scorer.score_extraction(
            truth.extraction, prediction.extraction if prediction else None
        )
        for field, value in extraction_score.field_scores.items():
            field_totals[field.value] += value
        # as Kaggle counts it: a row without a readable extraction also loses its decision
        right = bool(prediction and prediction.extraction is not None)
        right = right and prediction.disposition is truth.disposition
        samples.append((extraction_score.weighted_mean, truth.disposition, right))
        decided = prediction.disposition if prediction else None
        false_pays += truth.disposition is Disposition.NOT_PAY and decided is Disposition.PAY
        false_refusals += truth.disposition is Disposition.PAY and decided is not Disposition.PAY
        by_format[invoice_format(truth.id)].append(truth)

    per_format = {}
    for name, format_truths in sorted(by_format.items()):
        format_ids = {truth.id for truth in format_truths}
        sub = Scorer.run(format_truths, [p for p in predictions if p.id in format_ids])
        per_format[name] = {
            "n": sub.invoice_count,
            "extraction": round(sub.extraction_score, 4),
            "decision": round(sub.classification_score, 4),
        }

    return {
        "split": split,
        "n": run.invoice_count,
        "extraction": round(run.extraction_score, 4),
        "decision": round(run.classification_score, 4),
        "product": round(run.leaderboard_score, 4),
        "false_pays": false_pays,
        "false_refusals": false_refusals,
        "predictions_sha256": hashlib.sha256(predictions_path.read_bytes()).hexdigest()[:16],
        "per_field_json": json.dumps(
            {field: round(total / len(truths), 4) for field, total in field_totals.items()}
        ),
        "per_format_json": json.dumps(per_format),
        "interval": interval(samples),
    }


def interval(samples: list[tuple[float, Disposition, bool]], draws: int = 2000) -> tuple[float, float]:
    """The 95% bootstrap interval of the product over the invoices: a smaller difference is noise."""

    def product(sample: list[tuple[float, Disposition, bool]]) -> float:
        extraction = sum(s[0] for s in sample) / len(sample)
        accuracies = [
            sum(s[2] for s in group) / len(group)
            for disposition in Disposition
            if (group := [s for s in sample if s[1] is disposition])
        ]
        return extraction * sum(accuracies) / len(accuracies)

    rng = random.Random(42)
    products = sorted(product(rng.choices(samples, k=len(samples))) for _ in range(draws))
    return round(products[int(0.025 * draws)], 4), round(products[int(0.975 * draws) - 1], 4)


def previous_best(split: str) -> dict | None:
    if not RUNS_FILE.exists():
        return None
    with RUNS_FILE.open(newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["split"] == split]
    return max(rows, key=lambda row: float(row["product"]), default=None)


def append(row: dict) -> None:
    RUNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    is_new = not RUNS_FILE.exists()
    with RUNS_FILE.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        if is_new:
            writer.writeheader()
        writer.writerow({column: row.get(column, "") for column in COLUMNS})


def table(row: dict, best: dict | None) -> str:
    """The results table of the skill: previous best, this run, delta, then the biggest movement."""
    keys = ["extraction", "decision", "product", "false_pays", "false_refusals", "sec_per_invoice"]
    header = (
        "| Run | Commit | Model | Split | Extraction | Decision | Product | False pays "
        "| False refusals | s/invoice |"
    )
    lines = [header, "|" + "---|" * 10]

    def line(name: str, r: dict) -> str:
        cells = [str(r.get(key, "")) for key in keys]
        return (
            f"| {name} | {r['commit']} | {r['llm_name']} | {r['split']} | "
            + " | ".join(cells)
            + " |"
        )

    if best:
        lines.append(line("previous best", best))
    lines.append(line("this run", row))
    low, high = row["interval"]
    noise = f"\n\nProduct 95% interval (bootstrap over the {row['n']} invoices): {low:.4f}-{high:.4f}."
    if not best:
        return "\n".join(lines) + noise + "\nFirst run on this split: it is the baseline."

    def delta(key: str) -> str:
        try:
            return f"{float(row[key]) - float(best[key]):+.4g}"
        except (ValueError, KeyError):
            return ""

    lines.append("| delta | | | | " + " | ".join(delta(key) for key in keys) + " |")
    old, new = json.loads(best["per_field_json"]), json.loads(row["per_field_json"])
    field, change = max(((f, new[f] - old.get(f, 0.0)) for f in new), key=lambda fc: abs(fc[1]))
    return "\n".join(lines) + noise + f"\nBiggest per-field movement: {field} {change:+.4f}."


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--split", choices=SPLITS[:2], required=True)
    parser.add_argument("--change", default="", help="one line, in plain words")
    parser.add_argument("--seconds", type=float, help="wall-clock seconds of the run on this split")
    parser.add_argument("--no-log", action="store_true", help="print the table, write no row")
    parser.add_argument("--model", help="the model that made the predictions; default: env LLM_NAME")
    arguments = parser.parse_args()
    if not arguments.no_log and not arguments.change.strip():
        raise SystemExit('Say what changed: CHANGE="..."')

    best = previous_best(arguments.split)
    row = score(arguments.predictions, arguments.split)
    row |= {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "who": _git("config", "user.name") or getpass.getuser(),
        "commit": _commit(),
        "llm_name": arguments.model or os.environ.get("LLM_NAME", ""),
        "change": arguments.change.strip() or "(peek)",
        "sec_per_invoice": round(arguments.seconds / row["n"], 2) if arguments.seconds else "",
    }
    if not arguments.no_log:
        append(row)
    print(table(row, best))
    where = "Not logged (peek)." if arguments.no_log else f"Logged to {RUNS_FILE}."
    print(f"\nPer format: {row['per_format_json']}\n{where}")


if __name__ == "__main__":
    main()

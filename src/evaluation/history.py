"""Prints the run log of a split as a markdown table, oldest first: the report's evaluation table.

uv run python -m evaluation.history [--split holdout]
"""

import argparse
import csv

from .run import RUNS_FILE

COLUMNS = [
    "timestamp",
    "who",
    "commit",
    "change",
    "extraction",
    "decision",
    "product",
    "false_pays",
    "sec_per_invoice",
    "kaggle_public",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--split", default="holdout", choices=["dev", "holdout"])
    arguments = parser.parse_args()

    if not RUNS_FILE.exists():
        raise SystemExit(f"{RUNS_FILE} does not exist yet: log a run with `make eval` first.")
    with RUNS_FILE.open(newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["split"] == arguments.split]
    if not rows:
        raise SystemExit(f"No {arguments.split} runs in {RUNS_FILE} yet.")

    rows.sort(key=lambda r: r["timestamp"])
    best = max(rows, key=lambda r: float(r["product"]))
    print("| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS))
    for row in rows:
        mark = " **(best)**" if row is best else ""
        cells = [row["timestamp"][5:16].replace("T", " ")] + [row[c] for c in COLUMNS[1:]]
        print("| " + " | ".join(cells) + f"{mark} |")
    first = rows[0]
    print(
        f"\n{len(rows)} {arguments.split} runs; product {first['product']} → {best['product']} "
        f"(best: {best['change']}, {best['commit']})."
    )


if __name__ == "__main__":
    main()

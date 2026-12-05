"""Apply the digit check to a completed Apertus run or combined candidate, then measure paired decisions."""

import argparse
import csv
import gzip
import json
import os
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from evaluation.common import DATA_DIR, HOLDOUT_FILE
from utils.metric import Scorer, SubmissionReader
from utils.models import InvoiceExtraction

from . import digit_ocr, digit_repair, guard, ocr
from .decide import Records


def open_text(path):
    return (gzip.open if path.suffix == ".gz" else open)(path, "rt", newline="", encoding="utf-8")


def by_id(rows):
    result = {}
    for row in rows:
        if row["id"] in result:
            raise ValueError("duplicate invoice in an input")
        result[row["id"]] = row
    return result


def apply(rows, details, records, split, generate=False):
    if not details or any(d.keys() != by_id(rows).keys() for d in details):
        raise ValueError("the baseline and its readers must cover the same invoices")
    output, counts = [], Counter()
    for row in rows:
        reads = [d[row["id"]] for d in details]
        if any(
            "error" in r
            or "source" not in r
            or "raw" not in r
            or "error" in (r["raw"].get("_reread") or {})
            for r in reads
        ):
            raise ValueError("incomplete baseline reading")
        source = reads[0]["source"]
        if source["split"] != split or any(r["source"] != source for r in reads):
            raise ValueError("baseline readers used different input PDFs")
        reasons = {why for r in reads for why in r["reasons"] + r["raw"].get("_signals", [])}
        updated = row
        if (
            row["disposition"] == "not_pay"
            and reasons
            and reasons <= digit_repair.FIELDS_BY_REASON.keys()
            and all(r["disposition"] == "not_pay" for r in reads)
        ):
            counts["eligible"] += 1
            pdf = DATA_DIR / split / (row["id"] + ".pdf")
            views = {v for r in reads if (v := (r["raw"].get("_reread") or {}).get("text"))}
            if len(views) > 1:
                raise ValueError("independent OCR views disagree across the frozen readers")
            view = views.pop() if views else ocr.view_text(pdf, cache_only=not generate)
            if not guard.scan(view):
                x = InvoiceExtraction.model_validate_json(row["extraction"])
                primary = digit_ocr.read(pdf, source["sha256"], generate)
                witness = digit_repair.unique_candidate(
                    x,
                    reasons,
                    primary,
                    digit_repair.page_texts(view),
                    counts if split != "test" else None,
                )
                if witness is not None:
                    counts["asked"] += 1
                    answer = digit_repair.ask(witness, view)
                    new = digit_repair.confirm(x, witness, view, records, answer)
                    if new is not None:
                        updated = {
                            **row,
                            "extraction": new.model_dump_json(),
                            "disposition": answer["decision"],
                        }
                        counts["changed"] += 1
        output.append(updated)
    return output, counts


def write_csv(out, rows):
    out.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=out.parent, delete=False, newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["id", "extraction", "disposition"], lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
    os.replace(f.name, out)


def expected_ids(cohort):
    if cohort == "test":
        with (DATA_DIR / "submission.csv").open() as f:
            return set(by_id(csv.DictReader(f)))
    held = set(HOLDOUT_FILE.read_text().split())
    if cohort == "holdout":
        return held
    with (DATA_DIR / "train.csv").open() as f:
        dev = sorted({r["id"] for r in csv.DictReader(f)} - held)
    return set(dev[:100] if cohort == "damaged" else dev)


def paired(before, after):
    ids = set(by_id(before))
    with (DATA_DIR / "train.csv").open(encoding="utf-8") as f:
        labels = [row for row in csv.DictReader(f) if row["id"] in ids]
    truth = {row["id"]: row["disposition"] for row in labels}
    refs = SubmissionReader.read_ground_truths(pd.DataFrame(labels))
    result = {}
    for name, rows in [("baseline", before), ("candidate", after)]:
        predictions = SubmissionReader.read_predictions(pd.DataFrame(rows))
        metric = Scorer.run(refs, predictions)
        result[name] = {
            "false_refusals": sum(
                truth[r["id"]] == "pay" and r["disposition"] == "not_pay" for r in rows
            ),
            "false_pays": sum(
                truth[r["id"]] == "not_pay" and r["disposition"] == "pay" for r in rows
            ),
            "score": round(metric.leaderboard_score, 8),
        }
    changes = [
        b for a, b in zip(before, after, strict=True) if a["disposition"] != b["disposition"]
    ]
    result["new_wrong"] = sum(r["disposition"] != truth[r["id"]] for r in changes)
    result["new_false_pays"] = sum(
        r["disposition"] == "pay" and truth[r["id"]] == "not_pay" for r in changes
    )
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("baseline", type=Path)
    ap.add_argument(
        "details",
        nargs="+",
        type=Path,
        help="detail from every constituent reader, first run first",
    )
    ap.add_argument("--cohort", choices=["dev", "holdout", "damaged", "test"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--generate-ocr", action="store_true", help="fill missing CTC/independent OCR cache entries"
    )
    args = ap.parse_args()
    with open_text(args.baseline) as f:
        rows = list(csv.DictReader(f))
    if set(by_id(rows)) != expected_ids(args.cohort):
        raise ValueError("wrong invoice membership for this cohort")
    details = []
    for path in args.details:
        with open_text(path) as f:
            details.append(by_id(json.loads(line) for line in f))
    split = {"dev": "train", "holdout": "train", "damaged": "degraded", "test": "test"}[args.cohort]
    output, counts = apply(
        rows, details, Records.load(DATA_DIR / "elsinore.sqlite"), split, args.generate_ocr
    )
    if args.cohort == "test":
        print(f"Changed decisions: {counts['changed']} / {len(rows)}")
    else:
        result = paired(rows, output)
        print(
            json.dumps(
                {
                    "cohort": args.cohort,
                    "n": len(rows),
                    "eligible": counts["eligible"],
                    "has_alternative": counts["has_alternative"],
                    "unique_check": counts["unique_check"],
                    "asked": counts["asked"],
                    "changed": counts["changed"],
                    **result,
                }
            )
        )
        if result["new_wrong"] or result["new_false_pays"]:
            raise SystemExit("labelled regression gate failed")
    write_csv(args.out, output)


if __name__ == "__main__":
    main()

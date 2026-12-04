"""Read and decide a set of invoices; write a submission CSV and a detail file for the viewer.

    uv run python -m panky.run --split train --limit 40 --out train_submission.csv
    uv run python -m panky.run --split test --out submission.csv
"""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from .decide import Records, corrected, decide_all
from .extract import extract
from .ocr import document_text

DATA = Path("data")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--images", action="store_true", help="also send the page images to Apertus")
    ap.add_argument("--ids", default=None, help="file with one invoice id per line (e.g. make split-ids SPLIT=dev)")
    args = ap.parse_args()

    files = sorted((DATA / args.split).glob("*.pdf"))
    if args.ids:
        wanted = set(Path(args.ids).read_text().split())
        files = [f for f in files if f.stem in wanted]
    if args.limit:
        files = files[: args.limit]
    rec = Records.load(DATA / "elsinore.sqlite")

    def one(path: Path) -> dict:
        try:
            x, raw = extract(path, model=args.model, images=args.images)
        except Exception as error:  # noqa: BLE001 - one bad invoice must not stop the run; it is reported below
            return {"id": path.stem, "error": repr(error)}
        return {"id": path.stem, "extraction": x, "raw": raw}

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(one, files))
    for attempt in range(2):  # gateway timeouts and 429s: retry the failed invoices, slower each time
        failed = [i for i, r in enumerate(results) if "error" in r]
        if not failed:
            break
        time.sleep(10 * (attempt + 1))
        with ThreadPoolExecutor(max(1, args.workers // 2)) as pool:
            for i, r in zip(failed, pool.map(one, [files[i] for i in failed]), strict=True):
                results[i] = r

    # Decide once every invoice is read: the rules check the fields against the OCR text, and one
    # rule compares each vendor's IBAN with the one its other invoices in the batch use.
    texts = [document_text(f) if "extraction" in r else "" for f, r in zip(files, results, strict=True)]
    decisions = decide_all([(r.get("extraction"), t) for r, t in zip(results, texts, strict=True)], rec)
    for r, t, (disposition, reasons) in zip(results, texts, decisions, strict=True):
        # reasons that are no scored field: VAT arithmetic, text addressed to the reader (extract.signals)
        reasons = reasons + r.get("raw", {}).get("_signals", [])
        r["disposition"], r["reasons"] = ("not_pay" if reasons else disposition), reasons
        if "extraction" in r:
            r["extraction"] = corrected(r["extraction"], t)

    errors = [r for r in results if "error" in r]
    for r in errors:
        print("ERROR", r["id"], r["error"])
    rows = [{"id": r["id"],
             # "{}" keeps the row readable, so its not_pay decision is still scored
             "extraction": r["extraction"].model_dump_json() if "extraction" in r else "{}",
             "disposition": r.get("disposition", "not_pay")} for r in results]
    out = Path(args.out or f"{args.split}_submission.csv")
    pd.DataFrame(rows).to_csv(out, index=False)
    detail = Path("logs") / f"{out.stem}_detail.jsonl"
    detail.parent.mkdir(exist_ok=True)
    with detail.open("w") as f:
        for r in results:
            f.write(json.dumps({k: (v.model_dump(mode="json") if k == "extraction" else v)
                                for k, v in r.items()}, ensure_ascii=False) + "\n")
    print(f"{len(rows)} invoices -> {out} ({len(errors)} errors), detail in {detail}")


if __name__ == "__main__":
    main()

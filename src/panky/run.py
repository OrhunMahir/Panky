"""Read and decide a set of invoices; write a submission CSV and a detail file for the viewer.

    uv run python -m panky.run --split train --limit 40 --out train_submission.csv
    uv run python -m panky.run --split test --out submission.csv

A run over the whole test set is a submission: its CSV is written only when every invoice was read without a
failure. Otherwise the run says what is wrong and ends with exit code 1 (--allow-errors writes the CSV anyway).
"""

import argparse
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd

from utils.metric import SubmissionReader
from utils.models import InvalidSubmission

from . import region
from .decide import Records, corrected, decide_all
from .extract import extract, kept, to_extraction
from .ocr import document_text, page_count, read_page
from .reread import ask, redecided, triggered

DATA = Path("data")
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: str) -> str:
    """Neutralise a CSV cell a spreadsheet would run as a formula (CSV/formula injection)."""
    return "'" + value if value.startswith(FORMULA_START) else value


def with_timeout(fn, seconds: float):
    """Run fn() in a daemon thread; raise TimeoutError if it takes longer.

    A daemon thread cannot block the end of the run, so one hostile or broken PDF costs one row, not the run.
    """
    box: dict = {}

    def target() -> None:
        try:
            box["value"] = fn()
        except BaseException as error:  # noqa: BLE001 - handed back to the caller below
            box["error"] = error

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        raise TimeoutError(f"no answer within {seconds:.0f} s")
    if "error" in box:
        raise box["error"]
    return box["value"]


def not_reached(result: dict) -> bool:
    """The strong model was never reached (429, timeout ...), so the base model read the invoice instead.

    An answer of the strong model that is no valid JSON is not meant: there the base model is the rule.
    """
    name = (result.get("raw", {}).get("_fallback") or "").split("(")[0]
    error = getattr(httpx, name, None)
    return isinstance(error, type) and issubclass(error, httpx.HTTPError)


def is_empty(value) -> bool:
    return all(map(is_empty, value.values())) if isinstance(value, dict) else value is None


def problems(results: list[dict], table: pd.DataFrame, files: list[Path]) -> list[str]:
    """Everything that must not be in a submission, one line each."""
    found = []
    for r in results:
        if "error" in r:
            found.append(f"{r['id']}: not read, {r['error']}")
        elif is_empty(to_extraction(r["raw"]).model_dump()):
            found.append(f"{r['id']}: Apertus answered nothing, every field is empty")
        elif not_reached(r):
            found.append(f"{r['id']}: the strong model was not reached, {r['raw']['_fallback']}")
    for f, r in zip(files, results, strict=True):
        if "error" not in r and not all(read_page(f, page)[1] for page in range(page_count(f))):
            found.append(f"{r['id']}: the OCR read nothing from a page that is not blank")
    wanted = DATA / "submission.csv"  # Kaggle's example: one row per invoice of the test set
    if wanted.exists():
        ids, mine = set(pd.read_csv(wanted, dtype=str)["id"]), {r["id"] for r in results}
        found += [f"{i}: missing" for i in sorted(ids - mine)]
        found += [f"{i}: not an invoice of the test set" for i in sorted(mine - ids)]
    elif not results:
        found.append(f"no invoices in {DATA / 'test'}")
    try:
        found += [f"{p.id}: a cell of its row cannot be read" for p in SubmissionReader.read_predictions(table)
                  if p.extraction is None or p.disposition is None]
    except InvalidSubmission as error:
        found.append(f"not a valid submission: {error}")
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="train")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", default=None)
    ap.add_argument("--images", action="store_true", help="also send the page images to Apertus")
    ap.add_argument("--ids", default=None, help="file with one invoice id per line (e.g. make split-ids SPLIT=dev)")
    ap.add_argument("--timeout", type=float, default=600, help="seconds one invoice may take before it is given up")
    ap.add_argument("--allow-errors", action="store_true", help="write the CSV of the test set even with failures")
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
            x, raw = with_timeout(lambda: extract(path, model=args.model, images=args.images), args.timeout)
        except Exception as error:  # noqa: BLE001 - one bad invoice must not stop the run; it is reported below
            return {"id": path.stem, "error": repr(error)}
        return {"id": path.stem, "extraction": x, "raw": raw}

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(one, files))
    for attempt in range(2):  # gateway timeouts and 429s: retry the failed invoices, slower each time
        failed = [i for i, r in enumerate(results) if "error" in r or not_reached(r)]
        if not failed:
            break
        time.sleep(10 * (attempt + 1))
        with ThreadPoolExecutor(max(1, args.workers // 2)) as pool:
            for i, r in zip(failed, pool.map(one, [files[i] for i in failed]), strict=True):
                if "error" not in r or "error" in results[i]:  # the base model's reading beats none
                    results[i] = r

    # Decide once every invoice is read: the rules check the fields against the OCR text.
    texts = [document_text(f) if "extraction" in r else "" for f, r in zip(files, results, strict=True)]
    decisions = decide_all([(r.get("extraction"), t) for r, t in zip(results, texts, strict=True)], rec)

    # Read again before refusing for a reading problem only (panky.reread); recorded in raw["_reread"].
    def second_look(i: int) -> None:
        r, (_, reasons) = results[i], decisions[i]
        if "extraction" in r and triggered(reasons, r["raw"]):
            try:
                r["raw"]["_reread"] = with_timeout(
                    lambda: ask(files[i], r["extraction"], r["raw"], texts[i], reasons, model=args.model), args.timeout)
            except Exception as error:  # noqa: BLE001 - no second look: the refusal stands
                r["raw"]["_reread"] = {"error": repr(error)}

    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(second_look, range(len(results))))
    failed = [i for i, r in enumerate(results) if "error" in r.get("raw", {}).get("_reread", {})]
    for i in failed:  # once more, slower (gateway timeouts, 429s)
        del results[i]["raw"]["_reread"]
        second_look(i)
    if still := [results[i]["id"] for i in failed if "error" in results[i]["raw"]["_reread"]]:
        # a refusal that stands only because Apertus could not be asked is no decision: no CSV is written
        raise SystemExit(f"the second look failed on {len(still)} invoice(s): {', '.join(still)}")

    # A third look by region when the second look left a refusal for reading problems only (panky.region).
    def third_look(i: int) -> None:
        r = results[i]
        if "extraction" not in r:
            return
        after = redecided(r["raw"], r["extraction"], texts[i], decisions[i], rec)[2]
        if region.triggered(after, r["raw"]):
            try:
                r["raw"]["_region"] = with_timeout(lambda: region.ask(
                    files[i], r["extraction"], r["raw"], texts[i], decisions[i], rec, model=args.model), args.timeout)
            except Exception as error:  # noqa: BLE001 - no third look: the refusal stands
                r["raw"]["_region"] = {"error": repr(error)}

    with ThreadPoolExecutor(max(1, args.workers // 2)) as pool:
        list(pool.map(third_look, range(len(results))))
    failed = [i for i, r in enumerate(results) if "error" in (r.get("raw", {}).get("_region") or {})]
    for i in failed:  # once more (gateway timeouts, 429s)
        del results[i]["raw"]["_region"]
        third_look(i)
    if still := [results[i]["id"] for i in failed if "error" in results[i]["raw"]["_region"]]:
        raise SystemExit(f"the third look failed on {len(still)} invoice(s): {', '.join(still)}")
    for r, t, decision in zip(results, texts, decisions, strict=True):
        keep = kept(r["raw"]) if "extraction" in r else frozenset()
        if "extraction" in r:
            r["extraction"], t, decision, keep = redecided(r["raw"], r["extraction"], t, decision, rec)
        disposition, reasons = decision
        # reasons that are no scored field: VAT arithmetic, text addressed to the reader (extract.signals)
        reasons = reasons + r.get("raw", {}).get("_signals", [])
        r["disposition"], r["reasons"] = ("not_pay" if reasons else disposition), reasons
        if "extraction" in r:
            # a printed value is written over the reading only where Apertus chose it (extract.confirm_with_page)
            r["extraction"] = corrected(
                r["extraction"], t, keep=keep, rec=rec, terms=r["raw"].get("payment_terms_days")
            )

    errors = [r for r in results if "error" in r]
    for r in errors:
        print("ERROR", r["id"], r["error"])
    rows = [{"id": safe_cell(r["id"]),
             # "{}" keeps the row readable, so its not_pay decision is still scored
             "extraction": safe_cell(r["extraction"].model_dump_json() if "extraction" in r else "{}"),
             "disposition": safe_cell(r.get("disposition", "not_pay"))} for r in results]
    for f, r in zip(files, results, strict=True):  # evaluation.replay checks that it has the same PDF
        r["source"] = {"split": args.split, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
    out = Path(args.out or f"{args.split}_submission.csv")
    detail = Path("logs") / f"{out.stem}_detail.jsonl"
    detail.parent.mkdir(exist_ok=True)
    with detail.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps({k: (v.model_dump(mode="json") if k == "extraction" else v)
                                for k, v in r.items()}, ensure_ascii=False) + "\n")
    table = pd.DataFrame(rows, columns=["id", "extraction", "disposition"])
    if args.split == "test" and not args.limit and not args.ids and (found := problems(results, table, files)):
        print("\n".join(["", f"{len(found)} PROBLEM(S) IN THIS SUBMISSION:", *found]), file=sys.stderr)
        if not args.allow_errors:
            sys.exit(f"{out} was NOT written (an older file of that name is not from this run). Detail in {detail}")
    table.to_csv(out, index=False, lineterminator="\n")  # same bytes on every system
    print(f"{len(rows)} invoices -> {out} ({len(errors)} errors), detail in {detail}")


if __name__ == "__main__":
    main()

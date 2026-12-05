"""One invoice in, one answer out: the pipeline of C12 for PDFs that arrive one at a time.

    uv run python -m panky.one invoice.pdf [more.pdf ...] [--mode cascade|full] [--csv out.csv] [--fresh] [--each]

For each PDF it prints one JSON line: the fields, pay or not_pay, the reasons of a refusal, which readings
were run and why, and the seconds each step took. This is what a booking system would call.

The steps are those of `make reproduce-c12`, run by the same code (panky.run for every reading, then
panky.cascade, which is second_opinion, agreement and vision_codes):

1. first reading: medium OCR, Apertus extracts and the rules decide;
2. vision reading: the page transcriptions (from the cache, or asked from the server VLM_BASE_URL names,
   panky.vlm_client), Apertus extracts;
3. only where they can change the answer (panky.cascade.why_more; about a quarter of invoices): the two
   readings with the small OCR models. --mode full runs them for every invoice, as the submission did.

Without a transcription and without VLM_BASE_URL an invoice gets the answer of the three OCR readings
(the pipeline without a vision model, `make reproduce-c11-ocr`).

--fresh uses empty caches for the OCR and for Apertus (the transcriptions are still read from cache/ocr),
so the seconds are those of a new invoice. Given the 200 test PDFs, --csv writes the file of C12.
"""

import argparse
import csv
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import agreement, cascade, llm, ocr, run, second_opinion, vlm_client

_engines: dict[str, tuple] = {}  # the OCR engines of each reader, kept while another one reads


def use(reader: str, rows: str) -> None:
    """Switch panky.ocr to another reading (what PANKY_READER and PANKY_ROWS set for a whole process)."""
    _engines[ocr.READER] = (ocr._engine, ocr._plain_engine)
    ocr.READER, ocr.ROWS = reader, rows
    ocr._engine, ocr._plain_engine = _engines.get(reader, (None, None))


def reading(files: list[Path], reader: str, rows: str, work: Path, stem: str, workers: int) -> tuple[dict, dict, float, dict]:
    """panky.run over the files with one reader: (row by id, reasons by id, seconds, error by id)."""
    inbox = work / "data" / stem
    inbox.mkdir(parents=True)
    for file in files:
        (inbox / file.name).symlink_to(file.resolve())
    out = work / f"{stem}.csv"
    use(reader, rows)
    argv, data = sys.argv, run.DATA
    sys.argv, run.DATA = ["panky.run", "--split", stem, "--out", str(out), "--workers", str(workers)], work / "data"
    started = time.time()
    try:
        run.main()
    finally:
        sys.argv, run.DATA = argv, data
    seconds = time.time() - started
    rows_by_id = {row["id"]: row for row in csv.DictReader(out.open(newline="", encoding="utf-8"))}
    detail = second_opinion.detail_of(out)
    reasons = second_opinion.reasons_by_id(detail)
    errors = {row["id"]: row["error"] for row in map(json.loads, detail.open(encoding="utf-8")) if "error" in row}
    detail.unlink()
    return rows_by_id, reasons, seconds, errors


def answers(files: list[Path], records: Path, mode: str = "cascade", workers: int = 8) -> list[dict]:
    """The answer of every file, in order: id, extraction, disposition, reasons, readings, why, seconds."""
    work = Path(tempfile.mkdtemp(prefix="panky_one_"))
    try:
        (work / "data").mkdir()
        (work / "data" / "elsinore.sqlite").symlink_to(records.resolve())
        seconds, none = {}, ({}, {}, 0.0, {})
        first, first_reasons, seconds["first"], errors = reading(files, "m2", "", work, "first", workers)
        started = time.time()
        for file in files:
            vlm_client.transcribe(file)
        seconds["transcription"] = time.time() - started
        seen = [file for file in files if vlm_client.available(file)]
        vision, _, seconds["vision"], _ = reading(seen, "q", "", work, "vision", workers) if seen else none

        why = {file.stem: (cascade.why_more(first[file.stem], first_reasons.get(file.stem, []), vision[file.stem])
                           if file.stem in vision else ["no_vision_reading"]) for file in files}
        more = [file for file in files if why[file.stem] or mode == "full"]
        second, second_reasons, seconds["second"], _ = reading(more, "2", "", work, "second", workers) if more else none
        third, third_reasons, seconds["third"], _ = reading(more, "2", "level", work, "third", workers) if more else none

        out = []
        for file in files:
            i = file.stem
            mine = (first[i], first_reasons.get(i, []))
            others = [(second[i], second_reasons.get(i, [])), (third[i], third_reasons.get(i, []))] if i in second else []
            combined = first[i]
            if others:
                combined = second_opinion.combine([mine[0]], {i: mine[1]}, [others[0][0]], {i: others[0][1]},
                                                  ([others[1][0]], {i: others[1][1]}))[0][0]
            if i in vision:  # C12; cascade.answer asks for the small readings only where they can matter
                row, _ = cascade.answer(mine, vision[i], lambda others=others: others)
            else:  # no vision reading: the three OCR readings, second opinion and agreement
                row = agreement.agreed([combined], [[mine[0]], *[[r] for r, _ in others]])[0][0]
            if i in errors:
                reasons = [f"not_read: {errors[i]}"]
            elif row["disposition"] == "pay":
                reasons = []
            elif combined["disposition"] == "pay":
                reasons = ["invoice_number_not_confirmed"]  # panky.agreement
            else:
                reasons = mine[1]
            out.append({
                "id": i, "extraction": row["extraction"], "disposition": row["disposition"], "reasons": reasons,
                "readings": ["first"] + ["second", "third"] * bool(others) + ["vision"] * (i in vision),
                "why_more_readings": why[i],
            })
        for answer in out:
            answer["seconds_all_files"] = {key: round(value, 2) for key, value in seconds.items()}
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def fresh_caches(files: list[Path]) -> None:
    """Empty caches for OCR and Apertus; the committed transcriptions of these files are carried over."""
    committed = ocr.CACHE
    ocr.CACHE = Path(tempfile.mkdtemp(prefix="panky_ocr_"))
    llm.CACHE_DIR = Path(tempfile.mkdtemp(prefix="panky_llm_"))
    for file in files:
        for index in range(ocr.page_count(file)):
            name = vlm_client.cached(file, index).name
            if (committed / name).exists():
                shutil.copy(committed / name, ocr.CACHE / name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--mode", choices=("cascade", "full"), default="cascade")
    parser.add_argument("--records", type=Path, default=Path("data/elsinore.sqlite"))
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--csv", type=Path, help="also write id, extraction, disposition as a submission file")
    parser.add_argument("--fresh", action="store_true", help="empty OCR and Apertus caches: time a new invoice")
    parser.add_argument("--each", action="store_true", help="one invoice after the other (seconds per invoice)")
    args = parser.parse_args()
    if args.fresh:
        fresh_caches(args.files)
    started = time.time()
    with open(os.devnull, "w") as quiet:  # panky.run prints its own summary lines; keep stdout for the answers
        stdout, sys.stdout = sys.stdout, quiet
        try:
            groups = [[file] for file in args.files] if args.each else [args.files]
            out = [answer for group in groups for answer in answers(group, args.records, args.mode, args.workers)]
        finally:
            sys.stdout = stdout
    total = time.time() - started
    for answer in out:
        print(json.dumps({**answer, "extraction": json.loads(answer["extraction"] or "{}")}, ensure_ascii=False))
    more = sum(bool(answer["why_more_readings"]) for answer in out)
    print(f"{len(out)} invoice(s) in {total:.1f} s; small readings needed for {more}", file=sys.stderr)
    if args.each:  # per invoice: the sum of its steps, as they ran one after the other
        took = sorted(sum(answer["seconds_all_files"].values()) for answer in out)
        steps = {key: round(sum(a["seconds_all_files"][key] for a in out) / len(out), 2) for key in out[0]["seconds_all_files"]}
        print(f"seconds per invoice: mean {sum(took) / len(took):.1f}, median {took[len(took) // 2]:.1f}, "
              f"min {took[0]:.1f}, max {took[-1]:.1f}; mean per step {steps}", file=sys.stderr)
    else:
        print(f"steps {out[0]['seconds_all_files']}", file=sys.stderr)
    if args.csv:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["id", "extraction", "disposition"], lineterminator="\n",
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(out)


if __name__ == "__main__":
    main()

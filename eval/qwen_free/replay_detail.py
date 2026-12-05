"""Replay a detail file with the current code and also write a detail file with the new reasons."""
import json, sys
from pathlib import Path
import pandas as pd
from evaluation import replay as R
detail, out, newdetail = map(Path, sys.argv[1:4])
rows = [json.loads(l) for l in detail.open(encoding="utf-8")]
readings = [R.to_extraction(r["raw"]) if "raw" in r else None for r in rows]
pdfs = [R.source_pdf(r, sys.argv[4] if len(sys.argv) > 4 else "train") if "raw" in r else None for r in rows]
texts = [R.document_text(p) if p else "" for p in pdfs]
records = R.Records.load(R.DATA_DIR / "elsinore.sqlite")
decisions = R.decide_all(list(zip(readings, texts, strict=True)), records)
table, det = [], []
for row, reading, pdf, page, decision in zip(rows, readings, pdfs, texts, decisions, strict=True):
    found = R.page_signals(pdf, page) if pdf else []
    keep = R.kept(row["raw"]) if reading else frozenset()
    if reading:
        reading, page, decision, keep = R.redecided(row["raw"], reading, page, decision, records)
    disposition, reasons = decision
    reasons = list(reasons) + [f"signal:{s}" for s in found]
    disp = "not_pay" if reasons else disposition
    ext = R.corrected(reading, page, keep=keep, rec=records, terms=row["raw"].get("payment_terms_days")).model_dump_json() if reading else "{}"
    table.append({"id": row["id"], "extraction": ext, "disposition": disp})
    det.append({**row, "disposition": disp, "reasons": reasons})
pd.DataFrame(table).sort_values("id").to_csv(out, index=False, lineterminator="\n")
newdetail.parent.mkdir(parents=True, exist_ok=True)
with newdetail.open("w", encoding="utf-8") as f:
    for d in det: f.write(json.dumps(d, ensure_ascii=False) + "\n")
print(len(table), "->", out)

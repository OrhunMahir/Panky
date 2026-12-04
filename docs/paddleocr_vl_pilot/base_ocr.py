import json, sys
from pathlib import Path
from panky import ocr
ids = json.load(open(sys.argv[1]))
out = Path(sys.argv[2]); res = json.loads(out.read_text()) if out.exists() else {}
for i in ids:
    if i in res: continue
    p = Path(f"data/degraded/{i}.pdf")
    res[i] = {"first": ocr.document_text(p), "view": ocr.view_text(p)}
    out.write_text(json.dumps(res)); print(i, flush=True)

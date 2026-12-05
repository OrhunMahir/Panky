"""Compare an OCR speed setting with the default reading: seconds per page and how many page texts are identical.

    PANKY_READER=m2 PANKY_OCR_ONE_DETECTION=1 PANKY_OCR_THREADS=8 uv run python -m evaluation.ocr_speed --cache data/test/doc-0*.pdf

The environment sets the new reading. With --cache it is compared with the committed text of each page
(cache/ocr, read with the defaults); without, with a default reading made in this process, which is timed too."""
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

from panky import ocr

args = sys.argv[1:]
use_cache = "--cache" in args
files = [Path(a) for a in args if a != "--cache"]
committed = ocr.CACHE
def fresh_cache(): ocr.CACHE = Path(tempfile.mkdtemp())
def run():
    fresh_cache(); out = {}; start = time.time()
    for f in files:
        for i in range(ocr.page_count(f)):
            out[(f.name, i)] = ocr.page_text(f, i)
    return out, time.time() - start
fresh_cache(); ocr.page_text(files[0], 0)  # load models
new, seconds = run()
if use_cache:
    ref = {}
    for f in files:
        for i in range(ocr.page_count(f)):
            name = f"{f.name}:{f.stat().st_size}:{i}:3.0:{ocr.READER}" + (":level1" if ocr.ROWS else "")
            c = committed / f"{hashlib.sha256(name.encode()).hexdigest()}.json"
            if c.exists(): ref[(f.name, i)] = json.loads(c.read_text())["text"]
    ref_seconds = None
else:
    one, ocr.ONE_DETECTION = ocr.ONE_DETECTION, False
    ref, ref_seconds = run(); ocr.ONE_DETECTION = one
same = sum(new[k] == v for k, v in ref.items())
print(json.dumps({"reader": ocr.READER, "rows": ocr.ROWS, "one_detection": ocr.ONE_DETECTION, "threads": ocr.THREADS,
  "pages": len(new), "s_per_page": round(seconds / len(new), 2), "ref_s_per_page": ref_seconds and round(ref_seconds / len(new), 2),
  "compared": len(ref), "identical": same}))

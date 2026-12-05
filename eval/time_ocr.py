"""Seconds per page and per document of the OCR reading set by PANKY_READER / PANKY_ROWS, on the first 12 PDFs of a folder.
    uv run python eval/time_ocr.py eval/redteam
Calls render and read directly, so no cache is read or written."""

import glob
import sys
import time
from pathlib import Path

from panky import ocr

pdfs = sorted(glob.glob(sys.argv[1] + "/*.pdf"))[:12]
ocr.engine()  # warm (download/load)
t0 = time.time()
pages = 0
per = []
for p in pdfs:
    n = ocr.page_count(Path(p))
    pages += n
    s = time.time()
    for i in range(n):
        img = ocr.render(Path(p), i, 3.0)
        ocr.read(img)
    per.append(time.time() - s)
tot = time.time() - t0
print(
    f"READER={ocr.READER} ROWS={ocr.ROWS} docs={len(pdfs)} pages={pages} s/page={tot / pages:.2f} s/doc mean={tot / len(pdfs):.2f} max={max(per):.2f}"
)

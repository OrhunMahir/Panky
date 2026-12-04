"""Paths, the training answers, the splits and the format of an invoice, shared by the tools."""

import json
import os
from functools import cache
from pathlib import Path

import pandas as pd

from utils.metric import SubmissionReader
from utils.models import GroundTruth

# DATA_DIR and EVAL_DIR let the tests run on a scratch copy; the defaults are the repo's.
DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
EVAL_DIR = Path(os.environ.get("EVAL_DIR", "eval"))
HOLDOUT_FILE = EVAL_DIR / "holdout_ids.txt"
SPLITS = ("dev", "holdout", "all")


def read_table(path: Path) -> pd.DataFrame:
    """A submission-shaped CSV, every cell as text, as utils/score.py reads it."""
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def ground_truths() -> list[GroundTruth]:
    """The answers of every training invoice, from data/train.csv."""
    return SubmissionReader.read_ground_truths(read_table(DATA_DIR / "train.csv"))


def split_ids(split: str) -> set[str]:
    """The ids of a split: the holdout file, every other training id (dev), or all of them."""
    all_ids = {truth.id for truth in ground_truths()}
    if split == "all":
        return all_ids
    if not HOLDOUT_FILE.exists():
        raise SystemExit(f"{HOLDOUT_FILE} does not exist yet: run `make holdout` first.")
    holdout = set(HOLDOUT_FILE.read_text().split())
    return holdout if split == "holdout" else all_ids - holdout


def invoice_pdf(invoice_id: str, degraded: bool = False) -> Path:
    """The PDF of a training invoice, or of its degraded copy."""
    return DATA_DIR / ("degraded" if degraded else "train") / f"{invoice_id}.pdf"


@cache
def _format_cache() -> dict[str, str]:
    path = EVAL_DIR / "cache" / "formats.json"
    return json.loads(path.read_text()) if path.exists() else {}


def invoice_format(invoice_id: str) -> str:
    """`digital` when page 1 has a usable text layer, otherwise `image` (a scan or a photo).

    shortcut: scans and photos are one class; split them once someone has looked at the data.
    """
    formats = _format_cache()
    if invoice_id not in formats:
        import pdfplumber

        with pdfplumber.open(invoice_pdf(invoice_id)) as pdf:
            text = (pdf.pages[0].extract_text() or "") if pdf.pages else ""
        formats[invoice_id] = "digital" if len(text.strip()) >= 20 else "image"
        path = EVAL_DIR / "cache" / "formats.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(formats, indent=0, sort_keys=True))
    return formats[invoice_id]

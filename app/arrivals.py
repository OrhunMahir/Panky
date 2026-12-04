"""New invoices that somebody drops on the main page: a PDF or a photo, checked before anything reads it."""

import hashlib
import io
import json
import warnings
from pathlib import Path

import results
from PIL import Image, ImageOps
from words import t

from panky import ocr
from panky.decide import number_key, uid_key
from panky.run import with_timeout

FOLDER = results.ROOT / "logs" / "new"
results.PDF_DIRS += (FOLDER,)
TEST = results.ROOT / "data" / "test"
TRAIN = results.ROOT / "data" / "train"
LARGEST = 20_000_000  # bytes
MOST_PAGES = 10
A4_HEIGHT = 11.69  # inches


class NotPossible(Exception):
    """The file is no invoice we can read; the text says why, for the person who dropped it."""


def same_file(content: bytes, files: list[Path]) -> Path | None:
    return next(
        (f for f in files if f.stat().st_size == len(content) and f.read_bytes() == content), None
    )


def kept_for_the_final_test(content: bytes) -> bool:
    """Nobody looks at the invoices of the test set and of the holdout one by one."""
    holdout = results.HOLDOUT.read_text().split() if results.HOLDOUT.exists() else []
    files = [*TEST.glob("*.pdf"), *(TRAIN / f"{i}.pdf" for i in holdout)]
    return same_file(content, [f for f in files if f.exists()]) is not None


def photo_to_pdf(content: bytes) -> bytes:
    """The photo, upright, as a page of the size of an A4 sheet."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        photo = Image.open(io.BytesIO(content), formats=("JPEG", "PNG"))
    if photo.width * photo.height > 2 * ocr.MAX_PIXELS:
        raise NotPossible(t("This file is too large."))
    photo = ImageOps.exif_transpose(photo).convert("RGB")
    photo.thumbnail((3500, 3500))
    pdf = io.BytesIO()
    photo.save(pdf, "PDF", resolution=max(photo.size) / A4_HEIGHT, quality=92)
    return pdf.getvalue()


def save(content: bytes, known: list[str]) -> str:
    """Save the invoice and return its id: that of a known invoice, if it is the same file."""
    if len(content) > LARGEST:
        raise NotPossible(t("This file is too large."))
    if kept_for_the_final_test(content):
        raise NotPossible(t("This invoice is kept for the final test, so nobody may open it."))
    if found := same_file(content, [pdf for i in known if (pdf := results.find_pdf(i))]):
        return found.stem
    name = f"new-{hashlib.sha256(content).hexdigest()[:12]}"
    pdf = FOLDER / f"{name}.pdf"
    try:
        if not content.startswith(b"%PDF-"):
            content = photo_to_pdf(content)
        FOLDER.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(content)
        pages = with_timeout(lambda: ocr.page_count(pdf), 20)
    except NotPossible:
        raise
    except Exception as error:  # whatever is wrong with a file from outside
        pdf.unlink(missing_ok=True)
        raise NotPossible(t("Please use a PDF, JPG or PNG file.")) from error
    if not 0 < pages <= MOST_PAGES:
        pdf.unlink()
        raise NotPossible(t("This file has too many pages for an invoice."))
    return name


def refuse_if_twice(result: dict, being_paid: list[dict]) -> None:
    """The same invoice, scanned again, must not be paid again."""
    x = result["extraction"]
    this = uid_key(x["issuer"]["uid"]), number_key(x["number"])
    for other in being_paid:
        y = other["extraction"]
        if all(this) and this == (uid_key(y["issuer"]["uid"]), number_key(y["number"])):
            result["disposition"] = "not_pay"
            result["reasons"] = [*result["reasons"], "already_here"]
            return


def remember(result: dict) -> None:
    """For the next start of the site, which loads every detail file."""
    file = results.ROOT / "logs" / f"{result['id']}_detail.jsonl"
    file.write_text(json.dumps(result, ensure_ascii=False) + "\n", encoding="utf-8")

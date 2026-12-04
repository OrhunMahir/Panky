"""OCR ceiling benchmark: of the values the employee extracted, how many does an engine's text hold?

    uv run python -m evaluation.ocr_bench --engines pdftext,docling --split dev [--limit 50]
        [--degraded]

One pass/fail test per (invoice, field) whose answer is not null. Apertus cannot copy a value
the OCR never produced, so the hit rate is the ceiling of the extraction. Results go to
eval/ocr_bench/results.csv and results.md; OCR text is cached in eval/cache/ocr/.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
import os
import re
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import date

from utils.constants import FIELD_WEIGHTS, UID_VAT_SUFFIX, ExtractionScoringField
from utils.models import GroundTruth

from .common import EVAL_DIR, ground_truths, invoice_format, invoice_pdf, split_ids

OUT_DIR = EVAL_DIR / "ocr_bench"
CACHE_DIR = EVAL_DIR / "cache" / "ocr"

MONTHS = {  # en, de, fr, it
    1: ["january", "januar", "jänner", "janvier", "gennaio"],
    2: ["february", "februar", "février", "fevrier", "febbraio"],
    3: ["march", "märz", "maerz", "mars", "marzo"],
    4: ["april", "avril", "aprile"],
    5: ["may", "mai", "maggio"],
    6: ["june", "juni", "juin", "giugno"],
    7: ["july", "juli", "juillet", "luglio"],
    8: ["august", "août", "aout", "agosto"],
    9: ["september", "septembre", "settembre"],
    10: ["october", "oktober", "octobre", "ottobre"],
    11: ["november", "novembre"],
    12: ["december", "dezember", "décembre", "decembre", "dicembre"],
}

# (test name, path in the extraction, weight in the ceiling); currency and country are often
# implied rather than printed, so they are not tested.
ADDRESS_PARTS = ["street", "house_number", "zip", "city"]
TESTS = [
    ("number", "number"),
    ("issued_on", "issued_on"),
    ("due_on", "due_on"),
    ("issuer.name", "issuer.name"),
    ("issuer.uid", "issuer.uid"),
    *[(f"issuer.address.{part}", f"issuer.address.{part}") for part in ADDRESS_PARTS],
    ("subtotal", "subtotal"),
    ("total", "total"),
    ("payment.iban", "payment.iban"),
    ("payment.reference", "payment.reference"),
]
WEIGHTS = {
    name: float(FIELD_WEIGHTS[ExtractionScoringField(name)])
    for name, _ in TESTS
    if not name.startswith("issuer.address.")
}
WEIGHTS |= {
    f"issuer.address.{part}": FIELD_WEIGHTS[ExtractionScoringField.ISSUER_ADDRESS] / 5
    for part in ADDRESS_PARTS
}


def _spaces(text: str) -> str:
    return " ".join(text.lower().split())


def amount_forms(value: float) -> list[str]:
    """Ways an invoice prints an amount: 1234.50, 1'234.50, 1.234,50, 1 234,50, 189.– ..."""
    whole, cents = f"{value:.2f}".split(".")
    sign = "-" if whole.startswith("-") else ""
    digits = whole.lstrip("-")
    groups = [digits[max(0, i - 3) : i] for i in range(len(digits), 0, -3)][::-1]
    forms = set()
    for thousands in ["", "'", "’", " ", ",", "."]:
        for decimal in [".", ","]:
            if thousands != decimal:
                forms.add(f"{sign}{thousands.join(groups)}{decimal}{cents}")
    if cents == "00":
        forms |= {f"{sign}{digits}.-", f"{sign}{digits}.–", f"{sign}{digits}.—"}
    return sorted(forms)


def date_forms(day: date) -> list[str]:
    """Ways an invoice prints a date, lowercase: 2025-12-03, 03.12.2025, 3 december 2025 ..."""
    d, m, y = day.day, day.month, day.year
    forms = {day.isoformat()}
    for dd, mm in [(f"{d:02d}", f"{m:02d}"), (str(d), str(m))]:
        for separator in ".", "/", "-":
            forms |= {
                f"{dd}{separator}{mm}{separator}{y}",
                f"{dd}{separator}{mm}{separator}{y % 100:02d}",
            }
    for name in MONTHS[m]:
        forms |= {f"{d} {name} {y}", f"{d}. {name} {y}", f"{d:02d} {name} {y}", f"{name} {d}, {y}"}
    return sorted(forms)


def passes(name: str, value: object, text: str) -> bool:
    """Whether the OCR text holds the value, compared the way the scorer compares it."""
    if isinstance(value, float):
        flat = _spaces(text)
        return any(
            re.search(rf"(?<!\d){re.escape(form)}(?!\d)", flat) for form in amount_forms(value)
        )
    if isinstance(value, date):
        flat = _spaces(text)
        return any(
            re.search(rf"(?<![\d.]){re.escape(form)}(?!\d)", flat) for form in date_forms(value)
        )
    if name in ("payment.iban", "payment.reference"):
        return "".join(str(value).lower().split()) in "".join(text.lower().split())
    if name == "issuer.uid":
        return _spaces(UID_VAT_SUFFIX.sub("", " ".join(str(value).split()))) in _spaces(text)
    return _spaces(str(value)) in _spaces(text)


def field_value(truth: GroundTruth, path: str) -> object:
    value = truth.extraction
    for key in path.split("."):
        value = getattr(value, key)
    return value


# --- engines: each turns a PDF path into text ---------------------------------------------


def _pages_as_images(path, dpi: int = 200):
    import pypdfium2 as pdfium

    return [
        page.render(scale=dpi / 72).to_pil().convert("RGB") for page in pdfium.PdfDocument(path)
    ]


def engine_pdftext() -> Callable:
    import pdfplumber

    def read(path) -> str:
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    return read


def engine_docling() -> Callable:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(do_ocr=True)
    try:  # an open-weights OCR, never the OS's closed one (macOS Vision)
        from docling.datamodel.pipeline_options import RapidOcrOptions

        options.ocr_options = RapidOcrOptions()
    except ImportError:
        from docling.datamodel.pipeline_options import EasyOcrOptions

        options.ocr_options = EasyOcrOptions()
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    return lambda path: converter.convert(path).document.export_to_markdown()


def _lines(boxes, texts) -> str:
    """OCR boxes as lines: a box within half a box height of a line's first box joins it."""
    rows: list[list[tuple[float, str]]] = []
    anchor_y = anchor_h = 0.0
    for box, text in sorted(zip(boxes, texts), key=lambda item: item[0][:, 1].mean()):
        y, h = box[:, 1].mean(), box[:, 1].max() - box[:, 1].min()
        if not rows or abs(y - anchor_y) > 0.5 * max(h, anchor_h):
            rows.append([])
            anchor_y, anchor_h = y, h
        rows[-1].append((box[:, 0].min(), text))
    return "\n".join("  ".join(text for _, text in sorted(row)) for row in rows)


def engine_rapidocr() -> Callable:
    """RapidOCR (PP-OCR models, Apache) without Docling's layout step: ~1.3 s a page on a Mac CPU."""
    import numpy as np
    from rapidocr import RapidOCR

    ocr = RapidOCR()

    def weight(result) -> float:
        return sum(len(t) * s for t, s in zip(result.txts or (), result.scores or ()))

    def page_text(image) -> str:
        result = ocr(np.array(image))
        boxes = result.boxes
        if boxes is not None and len(boxes):
            widths = np.linalg.norm(boxes[:, 1] - boxes[:, 0], axis=1)
            heights = np.linalg.norm(boxes[:, 3] - boxes[:, 0], axis=1)
            # shortcut: mostly upright boxes means a page turned by 90 degrees; upside-down pages
            # keep their line order reversed (the recogniser flips each line), fix if error analysis shows it
            if (heights > widths).mean() > 0.5:
                turned = (ocr(np.array(image.rotate(a, expand=True))) for a in (90, 270))
                result = max([result, *turned], key=weight)
        return _lines(result.boxes, result.txts) if result.txts else ""

    return lambda path: "\n\n".join(page_text(image) for image in _pages_as_images(path))


def engine_paddle() -> Callable:
    import numpy as np
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(lang=os.environ.get("PADDLE_LANG", "en"), use_textline_orientation=True)

    def read(path) -> str:
        lines = []
        for image in _pages_as_images(path):
            for result in ocr.predict(np.array(image)):
                lines += result["rec_texts"]
        return "\n".join(lines)

    return read


def engine_apertus() -> Callable:
    from openai import OpenAI

    client = OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"])
    model = os.environ.get("LLM_VISION_NAME") or os.environ["LLM_NAME"]
    prompt = (
        "Transcribe all text on this invoice page exactly as printed, line by line. "
        "Keep numbers, IBANs, dates and names character for character. Output only the text."
    )

    def read(path) -> str:
        texts = []
        for image in _pages_as_images(path, dpi=150):
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
            response = client.chat.completions.create(
                model=model,
                temperature=0,
                max_tokens=2000,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": url}},
                        ],
                    }
                ],
            )
            texts.append(response.choices[0].message.content or "")
        return "\n".join(texts)

    return read


ENGINES = {
    "pdftext": engine_pdftext,
    "docling": engine_docling,
    "rapidocr": engine_rapidocr,
    "paddle": engine_paddle,
    "apertus": engine_apertus,
}
INSTALL = {
    "pdftext": "uv add pdfplumber",
    "docling": "make install-ocr",
    "rapidocr": "make install-ocr",
    "paddle": "make install-ocr",
    "apertus": "set LLM_* in .env (copy .env.example)",
}


def ocr_text(engine: str, read: Callable, path, warm: list) -> tuple[str, float | None]:
    """The engine's text for a PDF, from the cache when the same file was read before."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    cached = CACHE_DIR / engine / f"{digest}.json"
    if cached.exists():
        entry = json.loads(cached.read_text())
        return entry["text"], entry["seconds"]
    if not warm:  # the first read loads (or downloads) models; time the second
        read(path)
        warm.append(True)
    start = time.perf_counter()
    text = read(path)
    seconds = round(time.perf_counter() - start, 3)
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"text": text, "seconds": seconds}))
    return text, seconds


def run(engines: list[str], ids: list[str], degraded: bool) -> list[dict]:
    truths = {truth.id: truth for truth in ground_truths() if truth.id in set(ids)}
    rows = []
    for engine in engines:
        try:
            read = ENGINES[engine]()
        except (ImportError, KeyError) as error:
            raise SystemExit(
                f"Engine {engine!r} is not available ({error}). Install: {INSTALL.get(engine)}"
            )
        warm: list = []
        hits: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        seconds: dict[str, list[float]] = defaultdict(list)
        for invoice_id in sorted(truths):
            path = invoice_pdf(invoice_id, degraded)
            if not path.exists():
                raise SystemExit(
                    f"{path} is missing" + (": run `make degrade` first." if degraded else ".")
                )
            form = "degraded" if degraded else invoice_format(invoice_id)
            text, took = ocr_text(engine, read, path, warm)
            if took is not None:
                seconds[form].append(took)
            for name, path_in_extraction in TESTS:
                value = field_value(truths[invoice_id], path_in_extraction)
                if value is None:
                    continue
                cell = hits[(form, name)]
                cell[0] += passes(name, value, text)
                cell[1] += 1
        for (form, name), (passed, total) in sorted(hits.items()):
            rows.append(
                {
                    "engine": engine,
                    "format": form,
                    "field": name,
                    "passed": passed,
                    "tests": total,
                    "sec_per_page": round(sum(seconds[form]) / len(seconds[form]), 2)
                    if seconds[form]
                    else "",
                }
            )
    return rows


def weighted_ceiling(rows: list[dict]) -> float:
    """Hit rate per field, averaged with the scorer's weights over the fields that were tested."""
    by_field: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for row in rows:
        by_field[row["field"]][0] += row["passed"]
        by_field[row["field"]][1] += row["tests"]
    weight = sum(WEIGHTS[f] for f in by_field)
    return sum(WEIGHTS[f] * p / t for f, (p, t) in by_field.items()) / weight if weight else 0.0


def markdown(rows: list[dict]) -> str:
    engines = sorted({row["engine"] for row in rows})
    columns = sorted({(row["engine"], row["format"]) for row in rows})
    fields = [name for name, _ in TESTS if any(row["field"] == name for row in rows)]
    formats = sorted({row["format"] for row in rows})

    def rate(selected: list[dict]) -> str:
        passed, tests = sum(r["passed"] for r in selected), sum(r["tests"] for r in selected)
        return f"{passed / tests:.0%} ({tests})" if tests else ""

    def column(engine: str, form: str) -> list[dict]:
        return [r for r in rows if r["engine"] == engine and r["format"] == form]

    out = [
        "**Engine × field** (hit rate, number of tests)",
        "",
        "| Field | " + " | ".join(f"{e} · {f}" for e, f in columns) + " |",
        "|---|" + "---|" * len(columns),
    ]
    for field in fields:
        cells = [rate([r for r in column(e, f) if r["field"] == field]) for e, f in columns]
        out.append(f"| {field} | " + " | ".join(cells) + " |")
    ceilings = [f"**{weighted_ceiling(column(e, f)):.1%}**" for e, f in columns]
    out.append("| **weighted ceiling** | " + " | ".join(ceilings) + " |")
    out += [
        "",
        "**Engine × format** (weighted ceiling, tests; seconds per page on uncached reads)",
        "",
        "| Format | " + " | ".join(engines) + " |",
        "|---|" + "---|" * len(engines),
    ]
    for form in formats:
        cells = []
        for e in engines:
            selected = [r for r in rows if r["engine"] == e and r["format"] == form]
            speed = next((r["sec_per_page"] for r in selected if r["sec_per_page"] != ""), "")
            tests = sum(r["tests"] for r in selected)
            cell = f"{weighted_ceiling(selected):.1%} ({tests})" if tests else ""
            cells.append(cell + (f", {speed} s/p" if speed != "" and tests else ""))
        out.append(f"| {form} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def write(rows: list[dict]) -> None:
    """Merge into results.csv (replacing earlier rows of the same engine and format), redo results.md."""
    path = OUT_DIR / "results.csv"
    keep = []
    if path.exists():
        new_keys = {(r["engine"], r["format"]) for r in rows}
        with path.open(newline="") as file:
            keep = [
                dict(r, passed=int(r["passed"]), tests=int(r["tests"]))
                for r in csv.DictReader(file)
                if (r["engine"], r["format"]) not in new_keys
            ]
    all_rows = keep + rows
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    (OUT_DIR / "results.md").write_text(markdown(all_rows))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--engines", default="pdftext", help=f"comma-separated: {', '.join(ENGINES)}"
    )
    parser.add_argument("--split", default="dev", choices=["dev", "holdout", "all"])
    parser.add_argument("--limit", type=int, default=0, help="0 means every invoice of the split")
    parser.add_argument(
        "--degraded", action="store_true", help="read data/degraded/ copies instead"
    )
    arguments = parser.parse_args()

    ids = sorted(split_ids(arguments.split))
    ids = ids[: arguments.limit] if arguments.limit else ids
    rows = run([e.strip() for e in arguments.engines.split(",")], ids, arguments.degraded)
    if not rows:
        raise SystemExit("No tests ran: the split has no invoices with non-null fields.")
    write(rows)
    print((OUT_DIR / "results.md").read_text())
    print(f"Saved {OUT_DIR / 'results.csv'} and results.md.")


if __name__ == "__main__":
    main()

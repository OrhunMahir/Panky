"""Labels every invoice by language and format, with code only: writes eval/labels.csv.

    uv run python eval/label_invoices.py

Language: which language's invoice words occur most in the OCR text of page 1.
Format: `digital` has a text layer; a `photo` shows the dark table around the paper at the edges
of the page, a `scan` does not. On the 266 dev images, edge brightness leaves a clear gap
between the two groups (192 to 222), and the threshold sits in it.
It also writes eval/cache/spot_check.html: 20 random dev invoices to check the labels by eye.
Checked by a person on Fri 4 Dec: 20 of 20 right.
Test invoices are only labelled by this code, never by hand (Kaggle rule 6c).
"""

import base64
import csv
import io
import random
import unicodedata
from collections import Counter

import numpy as np
import pypdfium2 as pdfium

from evaluation.common import DATA_DIR, EVAL_DIR, split_ids
from panky import ocr

PHOTO_EDGE_BRIGHTNESS = 207
WORDS = {
    "DE": "rechnung betrag menge zahlbar mwst einzelpreis beschreibung fallig lieferschein zwischensumme",
    "FR": "facture montant quantite echeance tva libelle payer livraison reglement designation",
    "IT": "fattura importo quantita scadenza imponibile descrizione prezzo pagare consegna pagamento",
    "EN": "invoice amount quantity payable subtotal price delivery please payment description",
}


def language(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    counts = {code: sum(plain.count(word) for word in words.split()) for code, words in WORDS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else "unknown"


def invoice_format(pdf: pdfium.PdfDocument) -> str:
    page = pdf[0]
    if len(page.get_textpage().get_text_bounded().strip()) >= 20:
        return "digital"
    image = np.asarray(page.render(scale=0.5).to_pil().convert("L"), dtype=float)
    m = max(2, int(0.015 * min(image.shape)))
    edges = [image[:m], image[-m:], image[:, :m], image[:, -m:]]
    brightness = np.concatenate([edge.ravel() for edge in edges]).mean()
    return "photo" if brightness < PHOTO_EDGE_BRIGHTNESS else "scan"


def spot_check(rows: list[dict]) -> None:
    dev = split_ids("dev")
    candidates = [row for row in rows if row["id"] in dev]
    cells = []
    for row in random.Random(42).sample(candidates, min(20, len(candidates))):
        image = pdfium.PdfDocument(DATA_DIR / "train" / f"{row['id']}.pdf")[0].render(scale=0.9)
        buffer = io.BytesIO()
        image.to_pil().convert("RGB").save(buffer, "JPEG", quality=70)
        data = base64.b64encode(buffer.getvalue()).decode()
        cells.append(
            f"<figure><figcaption><b>{row['language']} / {row['format']}</b> {row['id']}</figcaption>"
            f"<img width=440 src='data:image/jpeg;base64,{data}'></figure>"
        )
    target = EVAL_DIR / "cache" / "spot_check.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "<meta charset=utf-8><body style='display:flex;flex-wrap:wrap;font:18px sans-serif'>"
        + "".join(cells),
        encoding="utf-8",
    )
    print(f"Check 20 labels by eye: {target}")


def main() -> None:
    rows = []
    for split in ("train", "test"):
        for path in sorted((DATA_DIR / split).glob("*.pdf")):
            pdf = pdfium.PdfDocument(path)
            text = ocr.page_text(path, 0)
            rows.append(
                {"id": path.stem, "split": split, "language": language(text), "format": invoice_format(pdf)}
            )
    with (EVAL_DIR / "labels.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "split", "language", "format"])
        writer.writeheader()
        writer.writerows(rows)
    for column in ("language", "format"):
        print(column, dict(Counter((row["split"], row[column]) for row in rows)))
    spot_check(rows)


if __name__ == "__main__":
    main()

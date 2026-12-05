"""Per-character evidence from the pinned PP-OCRv6 small recognizer, before CTCLabelDecode."""

import hashlib
import json
import os
from functools import cache
from itertools import groupby
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from . import ocr

# Changing weights, rendering, row assembly or thresholds requires a fresh cache namespace.
VERSION = "rapidocr3.10-v6small-3x-cls-level-k5-p90-v1"
LOW_CONFIDENCE = 0.90
TOP_K = 5
ASCII_DIGITS = "0123456789"
CACHE = Path("cache/digit")


def ctc_line(preds, alphabet):
    """Collapse CTC runs including blanks. A repeated digit after a blank is a new position."""
    text, digits, offset = [], [], 0
    for token, run in groupby(enumerate(preds.argmax(axis=1)), key=lambda item: item[1]):
        frames = [index for index, _ in run]
        if token == 0:
            continue
        glyph = alphabet[token]
        if len(glyph) == 1 and glyph in ASCII_DIGITS:
            # Use the strongest frame of this glyph, not a weak transition into the next glyph.
            frame = preds[frames[np.argmax(preds[frames, token])]]
            if frame[token] < LOW_CONFIDENCE:
                ranked = np.argsort(-frame, kind="stable")[:TOP_K]
                top = {
                    alphabet[i]: round(float(frame[i]), 6)
                    for i in ranked
                    if i != token and len(alphabet[i]) == 1 and alphabet[i] in ASCII_DIGITS
                }
                digits.append({"at": offset, "p": round(float(frame[token]), 6), "top": top})
        text.append(glyph)
        offset += len(glyph)
    return {"text": "".join(text), "digits": digits}


@cache
def engine():
    from rapidocr import ModelType, OCRVersion, RapidOCR

    return RapidOCR(
        params={
            "Rec.ocr_version": OCRVersion.PPOCRV6,
            "Rec.model_type": ModelType.SMALL,
            "Det.ocr_version": OCRVersion.PPOCRV6,
            "Det.model_type": ModelType.SMALL,
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
    )


def page_rows(image):
    reader = engine()
    image, operations = reader.preprocess_img(reader.load_img(image))
    if not ocr.has_ink(image):
        return []
    crops, detection = reader.detect_and_crop(image, operations)
    crops, _ = reader.cls_and_rotate(crops)
    rec = reader._load_rec_model()  # RapidOCR 3.10, the same session/dictionary as CTCLabelDecode
    alphabet = rec.postprocess_op.character
    ratios = [crop.shape[1] / crop.shape[0] for crop in crops]
    order = sorted(range(len(crops)), key=ratios.__getitem__)
    lines = [None] * len(crops)
    for start in range(0, len(order), rec.rec_batch_num):
        batch = order[start : start + rec.rec_batch_num]
        ratio = max(rec.rec_image_shape[2] / rec.rec_image_shape[1], *(ratios[i] for i in batch))
        images = np.stack([rec.resize_norm_img(crops[i], ratio) for i in batch])
        preds = rec.session(images)
        for i, raw in zip(batch, preds, strict=True):
            lines[i] = ctc_line(raw, alphabet)
    # Reuse the production geometry while retaining exact offsets in the assembled row.
    groups = ocr.lines_from_boxes(detection.boxes, [str(i) for i in range(len(lines))], level=True)
    rows = []
    for group in groups:
        parts, digits, offset = [], [], 0
        for i in map(int, group.split()):
            line = lines[i]
            digits.extend({**digit, "at": offset + digit["at"]} for digit in line["digits"])
            parts.append(line["text"])
            offset += len(line["text"]) + 3
        text = "   ".join(parts)
        if any(c in ASCII_DIGITS for c in text):
            rows.append({"text": text, "digits": digits})
    return rows


def read(pdf: Path, digest: str, generate: bool) -> list:
    """Read a content-addressed OCR entry or generate one from a verified PDF. Cache misses are fatal in replay."""
    key = hashlib.sha256(f"{VERSION}:{digest}".encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.is_file():
        entry = json.loads(path.read_text(encoding="utf-8"))
        if entry["version"] != VERSION or entry["sha256"] != digest:
            raise ValueError("digit OCR cache provenance mismatch")
        return entry["pages"]
    if not generate:
        raise FileNotFoundError(f"missing digit OCR cache entry {key}")
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError("digit OCR source PDF differs from the Apertus run")
    pages = [page_rows(ocr.render(pdf, n, 3.0)) for n in range(ocr.page_count(pdf))]
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"version": VERSION, "sha256": digest, "pages": pages}
    with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as out:
        json.dump(entry, out, ensure_ascii=False, separators=(",", ":"))
    os.replace(out.name, path)
    return pages

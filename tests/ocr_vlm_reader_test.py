import hashlib
import json

import pytest

from panky import ocr


def test_the_vision_reader_reads_only_its_cache(tmp_path, monkeypatch):
    pdf = tmp_path / "doc-x.pdf"
    pdf.write_bytes(b"%PDF-1.4 stub")
    monkeypatch.setattr(ocr, "READER", "q")
    monkeypatch.setattr(ocr, "CACHE", tmp_path)
    with pytest.raises(ocr.OcrError):  # no transcription: an error, never a guess
        ocr.read_page(pdf, 0)
    key = hashlib.sha256(f"doc-x.pdf:{pdf.stat().st_size}:0:q".encode()).hexdigest()
    (tmp_path / f"{key}.json").write_text(json.dumps({"text": "Rechnung Nr. 00012"}))
    assert ocr.read_page(pdf, 0) == ("Rechnung Nr. 00012", True)

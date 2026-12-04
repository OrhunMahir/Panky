"""New invoices on the demo site: what is taken, and that nothing is paid twice."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import arrivals
import results
from PIL import Image

from panky import ocr


@pytest.fixture(autouse=True)
def folders(tmp_path, monkeypatch):
    for name in ("FOLDER", "TEST", "TRAIN"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(arrivals, name, tmp_path / name)
    monkeypatch.setattr(results, "PDF_DIRS", (arrivals.TRAIN, arrivals.FOLDER))
    monkeypatch.setattr(results, "HOLDOUT", tmp_path / "holdout.txt")
    results.HOLDOUT.write_text("doc-held")


def picture(kind="PNG", size=(400, 560), pages=1):
    file, page = io.BytesIO(), Image.new("RGB", size, "white")
    more = {"save_all": True, "append_images": [page] * (pages - 1)} if kind == "PDF" else {}
    page.save(file, kind, **more)
    return file.getvalue()


@pytest.mark.parametrize("kind", ["PNG", "JPEG", "PDF"])
def test_a_pdf_or_a_photo_becomes_an_invoice(kind):
    name = arrivals.save(picture(kind), [])
    assert ocr.page_count(arrivals.FOLDER / f"{name}.pdf") == 1
    assert arrivals.save(picture(kind), []) == name or kind == "PDF"  # a PDF holds its time


@pytest.mark.parametrize(
    "content", [b"", b"<html>", b"%PDF-1.7 broken", picture("GIF"), picture("PDF", pages=11)]
)
def test_other_files_are_refused_and_not_kept(content):
    with pytest.raises(arrivals.NotPossible):
        arrivals.save(content, [])
    assert not list(arrivals.FOLDER.iterdir())


def test_a_file_that_is_too_large_is_refused(monkeypatch):
    monkeypatch.setattr(arrivals, "LARGEST", 100)
    with pytest.raises(arrivals.NotPossible):
        arrivals.save(picture(), [])


def test_nobody_opens_an_invoice_of_the_test_set_or_the_holdout():
    for file in (arrivals.TEST / "doc-secret.pdf", arrivals.TRAIN / "doc-held.pdf"):
        content = picture("PDF", size=(300 + len(file.stem), 500))
        file.write_bytes(content)
        with pytest.raises(arrivals.NotPossible, match="final test"):
            arrivals.save(content, [])


def test_a_known_file_is_the_same_invoice():
    content = picture("PDF")
    (arrivals.TRAIN / "doc-known.pdf").write_bytes(content)
    assert arrivals.save(content, ["doc-known"]) == "doc-known"


def test_another_scan_of_an_invoice_that_is_being_paid_is_refused():
    def result(uid, number):
        fields = {"issuer": {"uid": uid}, "number": number}
        return {"extraction": fields, "disposition": "pay", "reasons": []}

    paid = [result("CHE-123.456.788", "2026-001"), result(None, None)]
    again, other, unread = (
        result("CHE123456788 MWST", "2026-001"),
        result("CHE-123.456.788", "2026-002"),
        result(None, None),
    )
    for new in (again, other, unread):
        arrivals.refuse_if_twice(new, paid)
    assert (again["disposition"], again["reasons"]) == ("not_pay", ["already_here"])
    assert other["disposition"] == unread["disposition"] == "pay"

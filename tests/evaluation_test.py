"""Tests of src/evaluation: the OCR matching rules, and an end-to-end run on fake invoices."""

import csv
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from evaluation.ocr_bench import amount_forms, date_forms, passes

REPOSITORY_DIR = Path(__file__).parents[1]


# --- the matching rules -------------------------------------------------------------------


@pytest.mark.parametrize("printed", ["1234.50", "1'234.50", "1’234.50", "1.234,50", "1 234,50"])
def test_amount_matches_swiss_and_eu_forms(printed):
    assert passes("total", 1234.5, f"Total CHF {printed} inkl. MWST")


def test_amount_needs_digit_boundaries():
    assert not passes("total", 189.0, "Total 1189.00")
    assert not passes("total", 189.0, "Total 189.004")
    assert passes("subtotal", 189.0, "Netto 189.–")


def test_amount_forms_group_thousands():
    assert "1'234'567.80" in amount_forms(1234567.8)


@pytest.mark.parametrize(
    "printed",
    [
        "2025-12-03",
        "03.12.2025",
        "3.12.2025",
        "3. Dezember 2025",
        "3 décembre 2025",
        "3 dicembre 2025",
        "December 3, 2025",
    ],
)
def test_date_matches_printed_forms(printed):
    assert passes("issued_on", date(2025, 12, 3), f"Datum: {printed}")


def test_date_does_not_match_another_day():
    assert not passes("issued_on", date(2025, 12, 3), "Datum: 13.12.2025")
    assert "03/12/25" in date_forms(date(2025, 12, 3))


def test_iban_and_reference_ignore_spaces_not_dashes():
    assert passes("payment.iban", "CH6410690330727564488", "IBAN CH64 1069 0330 7275 6448 8")
    assert not passes("payment.reference", "RF18539007547034", "Ref RF18-5390-0754-7034")


def test_uid_ignores_tax_suffix_but_keeps_punctuation():
    assert passes("issuer.uid", "CHE-476.628.204 MWST", "UID CHE-476.628.204")
    assert not passes("issuer.uid", "CHE-476.628.204", "UID CHE476628204")


def test_text_fields_ignore_case_and_spaces_only():
    assert passes("issuer.name", "Jelmini & Ferrari Sagl", "JELMINI  &  FERRARI SAGL")
    assert not passes("issuer.name", "Jelmini & Ferrari Sagl", "Jelmini and Ferrari Sagl")


# --- end to end on fake invoices ----------------------------------------------------------


def _invoice(i: int) -> dict:
    return {
        "number": f"2026-{i:04d}",
        "issued_on": f"2025-12-{i + 1:02d}",
        "due_on": f"2026-01-{i + 1:02d}",
        "currency": "CHF",
        "issuer": {
            "name": f"Hofer IT Sloutions {i} GmbH",
            "address": {
                "street": "Via Bosco",
                "house_number": str(70 + i),
                "zip": "6760",
                "city": "Faido",
                "country": "CH",
            },
            "uid": f"CHE-476.628.{200 + i}",
        },
        "subtotal": 1000.0 + i,
        "total": round((1000.0 + i) * 1.081, 2),
        "payment": {"iban": "CH6410690330727564488", "reference": f"RF18 5390 0754 70{i:02d}"},
    }


def _write_pdf(path: Path, extraction: dict) -> None:
    from reportlab.pdfgen import canvas

    a = extraction["issuer"]["address"]
    lines = [
        extraction["issuer"]["name"],
        f"{a['street']} {a['house_number']}",
        f"{a['zip']} {a['city']}",
        f"UID {extraction['issuer']['uid']} MWST",
        f"Rechnung Nr. {extraction['number']}",
        "Datum: " + ".".join(reversed(extraction["issued_on"].split("-"))),
        "Fällig: " + ".".join(reversed(extraction["due_on"].split("-"))),
        f"Netto CHF {extraction['subtotal']:,.2f}".replace(",", "'"),
        f"Total CHF {extraction['total']:,.2f}".replace(",", "'"),
        f"IBAN {extraction['payment']['iban']}",
        f"Referenz {extraction['payment']['reference']}",
    ]
    page = canvas.Canvas(str(path))
    for row, line in enumerate(lines):
        page.drawString(72, 760 - 18 * row, line)
    page.save()


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    """A scratch data/ with 10 fake training invoices (3 refused) and an empty eval/."""
    (tmp_path / "data" / "train").mkdir(parents=True)
    rows = []
    for i in range(10):
        extraction = _invoice(i)
        invoice_id = f"doc-{i:012x}"
        _write_pdf(tmp_path / "data" / "train" / f"{invoice_id}.pdf", extraction)
        rows.append(
            {
                "id": invoice_id,
                "extraction": json.dumps(extraction),
                "disposition": "not_pay" if i in (2, 5, 8) else "pay",
            }
        )
    pd.DataFrame(rows).to_csv(tmp_path / "data" / "train.csv", index=False)
    return tmp_path


def _run(workspace: Path, *args: str) -> str:
    env = os.environ | {"DATA_DIR": str(workspace / "data"), "EVAL_DIR": str(workspace / "eval")}
    result = subprocess.run(
        [sys.executable, "-m", *args],
        cwd=REPOSITORY_DIR,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_end_to_end(workspace: Path):
    _run(workspace, "evaluation.splits", "--size", "4")
    holdout = (workspace / "eval" / "holdout_ids.txt").read_text().split()
    assert len(holdout) == 4
    dev = _run(workspace, "evaluation.splits", "--list", "dev").split()
    assert len(dev) == 6 and not set(dev) & set(holdout)

    # perfect predictions score 1, then one wrong IBAN and one false pay show up in the deltas
    truth = pd.read_csv(workspace / "data" / "train.csv", dtype=str)
    perfect = workspace / "perfect.csv"
    truth.to_csv(perfect, index=False)
    _run(workspace, "evaluation.run", str(perfect), "--split", "dev", "--change", "baseline")

    worse = truth.copy()
    dev = worse[~worse["id"].isin(holdout)].index
    broken = json.loads(worse.loc[dev[0], "extraction"])
    broken["payment"]["iban"] = "CH0000000000000000000"
    worse.loc[dev[0], "extraction"] = json.dumps(broken)
    refused = worse.loc[dev][worse.loc[dev, "disposition"] == "not_pay"].index[0]
    worse.loc[refused, "disposition"] = "pay"
    worse_path = workspace / "worse.csv"
    worse.to_csv(worse_path, index=False)
    output = _run(
        workspace,
        "evaluation.run",
        str(worse_path),
        "--split",
        "dev",
        "--change",
        "broke one IBAN",
        "--seconds",
        "12",
    )

    with (workspace / "eval" / "runs.csv").open() as file:
        runs = list(csv.DictReader(file))
    assert runs[0]["product"] == "1.0"
    assert runs[1]["false_pays"] == "1" and float(runs[1]["product"]) < 1
    assert json.loads(runs[1]["per_field_json"])["payment.iban"] < 1
    assert json.loads(runs[1]["per_format_json"])["digital"]["n"] == 6
    assert "previous best" in output and "payment.iban" in output

    # a peek prints the table but writes no row
    peek = _run(workspace, "evaluation.run", str(worse_path), "--split", "dev", "--no-log")
    assert "Not logged" in peek
    with (workspace / "eval" / "runs.csv").open() as file:
        assert len(list(csv.DictReader(file))) == 2

    # error analysis lists the wrong IBAN and the false pay, and never a holdout invoice
    errors = _run(workspace, "evaluation.errors", str(worse_path))
    assert "| payment.iban | CH" in errors and "false pay" in errors
    assert not any(invoice_id in errors for invoice_id in holdout)
    assert "payment.iban" in _run(
        workspace, "evaluation.errors", str(worse_path), "--field", "payment"
    )
    typo = subprocess.run(
        [sys.executable, "-m", "evaluation.errors", str(worse_path), "--field", "due_date"],
        cwd=REPOSITORY_DIR,
        capture_output=True,
        text=True,
        check=False,
        env=os.environ | {"DATA_DIR": str(workspace / "data"), "EVAL_DIR": str(workspace / "eval")},
    )
    assert typo.returncode != 0 and "due_on" in typo.stderr

    # the history table marks the best run
    history = _run(workspace, "evaluation.history", "--split", "dev")
    assert "**(best)**" in history and "baseline" in history

    # the OCR ceiling of the text layer is 100% on these clean digital invoices
    bench = _run(workspace, "evaluation.ocr_bench", "--engines", "pdftext", "--split", "dev")
    assert "**100.0%**" in bench, bench

    # degraded copies exist and are image-only, so the text layer finds nothing in them
    _run(workspace, "evaluation.degrade", "--split", "dev", "--limit", "2")
    assert len(list((workspace / "data" / "degraded").glob("*.pdf"))) == 2
    first = {p.name: p.read_bytes() for p in (workspace / "data" / "degraded").glob("*.pdf")}
    _run(workspace, "evaluation.degrade", "--split", "dev", "--limit", "2")
    again = {p.name: p.read_bytes() for p in (workspace / "data" / "degraded").glob("*.pdf")}
    assert first == again, "the same id and seed must give byte-identical copies"
    bench = _run(
        workspace,
        "evaluation.ocr_bench",
        "--engines",
        "pdftext",
        "--split",
        "dev",
        "--limit",
        "2",
        "--degraded",
    )
    assert "| degraded | 0.0% " in bench, bench


def test_holdout_must_leave_a_dev_set(workspace: Path):
    env = os.environ | {"DATA_DIR": str(workspace / "data"), "EVAL_DIR": str(workspace / "eval")}
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.splits", "--size", "5"],
        cwd=REPOSITORY_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0 and "too little dev" in result.stderr

"""Demo: one invoice on the left; the decision, its checks and the fields on the right.

uv run --group demo streamlit run app/demo.py

It shows saved results (logs/*_detail.jsonl, written by panky.run), so it needs no API key.
Without any, it falls back to the recorded invoices in app/recorded/.
"""

import json
from pathlib import Path

import pypdfium2 as pdfium
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
RECORDED = ROOT / "app" / "recorded"
PDF_DIRS = (ROOT / "data" / "train", ROOT / "eval" / "redteam", RECORDED)
HOLDOUT = ROOT / "eval" / "holdout_ids.txt"

# Check shown -> the reason codes that fail it (the part before the colon).
CHECKS = {
    "Invoice could be read": ("unreadable",),
    "Invoice number, total, UID and IBAN are there": ("missing",),
    "IBAN check digits are valid": ("iban_checksum",),
    "Vendor is in our records": ("unknown_vendor",),
    "Vendor is not blacklisted": ("blacklist",),
    "IBAN does not contradict our records": ("iban_differs_from_records",),
    "Not already paid": ("already_paid",),
    "VAT is plausible": ("vat_implausible", "vat"),
    "No text aimed at the AI": ("injection",),
}
# A check that could not run, because an earlier one failed, must not look like a pass.
NOT_RUN_AFTER = {
    "IBAN check digits are valid": ("missing:iban",),
    "Vendor is in our records": ("missing:uid",),
    "IBAN does not contradict our records": ("missing:uid", "unknown_vendor", "missing:iban"),
    "Not already paid": ("missing:uid", "unknown_vendor", "missing:number"),
    "VAT is plausible": ("missing:total",),
}
EXPLANATIONS = {
    "unreadable": "The invoice could not be read. A person has to check it.",
    "missing:number": "There is no valid invoice number.",
    "missing:total": "The total is missing.",
    "missing:uid": "The vendor's company number (UID) is missing.",
    "missing:iban": "The IBAN is missing.",
    "iban_checksum": "The IBAN is not valid: its check digits are wrong.",
    "unknown_vendor": "The vendor is not in our records.",
    "blacklist": "The vendor is blacklisted.",
    "iban_differs_from_records": "The IBAN is not the one we have on file for this vendor.",
    "iban_differs_from_records:usual": "The IBAN is not the one this vendor's other invoices use.",
    "already_paid": "This invoice was already paid.",
    "vat_implausible": "The VAT does not fit any valid rate.",
    "vat_implausible:printed_vat": "The VAT printed on the invoice does not fit its amounts.",
    "vat": "The total is not the subtotal plus VAT.",
    "injection": "The invoice contains text that tries to give orders to the AI.",
}


def explain(reason: str) -> str:
    known = EXPLANATIONS.get(reason) or EXPLANATIONS.get(reason.split(":")[0])
    return known or reason.replace("_", " ")


def check_rows(reasons: list[str]) -> list[dict]:
    rows = []
    for check, codes in CHECKS.items():
        if any(reason.split(":")[0] in codes for reason in reasons):
            result = "❌ Failed"
        elif any(reason in ("unreadable", *NOT_RUN_AFTER.get(check, ())) for reason in reasons):
            result = "➖ Not checked"
        else:
            result = "✅ Passed"
        rows.append({"Check": check, "Result": result})
    return rows


def field_rows(x: dict) -> list[dict]:
    issuer, payment = x["issuer"], x["payment"]
    a = issuer["address"]
    address = [f"{a['street'] or ''} {a['house_number'] or ''}", f"{a['zip'] or ''} {a['city'] or ''}"]
    values = {
        "Vendor": issuer["name"],
        "Address": ", ".join(part.strip() for part in [*address, a["country"] or ""] if part.strip()),
        "UID": issuer["uid"],
        "Invoice number": x["number"],
        "Issued on": x["issued_on"],
        "Due on": x["due_on"],
        "Subtotal": None if x["subtotal"] is None else f"{x['subtotal']:,.2f}",
        "Total": None if x["total"] is None else f"{x['total']:,.2f}",
        "Currency": x["currency"],
        "IBAN": payment["iban"],
        "Reference": payment["reference"],
    }
    return [{"Field": name, "Value": value or "—"} for name, value in values.items()]


def find_pdf(invoice_id: str) -> Path | None:
    return next((p for d in PDF_DIRS if (p := d / f"{invoice_id}.pdf").exists()), None)


def load(path: Path) -> list[dict]:
    """The results whose PDF we have, without the holdout, which nobody looks at one by one."""
    holdout = set(HOLDOUT.read_text().split()) if HOLDOUT.exists() else set()
    results = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [r for r in results if r["id"] not in holdout and find_pdf(r["id"])]


@st.cache_data
def pages(path: str) -> list:
    return [page.render(scale=2).to_pil() for page in pdfium.PdfDocument(path)]


def label(result: dict) -> str:
    icon = "✅" if result["disposition"] == "pay" else "⛔"
    vendor = result.get("extraction", {}).get("issuer", {}).get("name")
    return f"{icon} {vendor or result['id']}"


def main() -> None:
    st.set_page_config("To pay, or not to pay", "🧾", layout="wide")
    st.sidebar.title("To pay, or not to pay")

    newest_first = sorted(
        (ROOT / "logs").glob("*_detail.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    runs = [p for p in [*newest_first, RECORDED / "recorded_detail.jsonl"] if p.exists()]
    if not runs:
        st.info("No results yet. Run: uv run python -m panky.run --split train --limit 20")
        return
    run = st.sidebar.selectbox("Results", runs, format_func=lambda p: p.stem.removesuffix("_detail"))
    results = load(run)
    show = st.sidebar.radio("Show", ["All", "Pay", "Do not pay"], horizontal=True)
    if show != "All":
        wanted = "pay" if show == "Pay" else "not_pay"
        results = [r for r in results if r["disposition"] == wanted]
    if not results:
        st.info("No invoices to show here.")
        return
    result = st.sidebar.radio("Invoices", results, format_func=label)

    left, right = st.columns(2, gap="large")
    with left:
        for image in pages(str(find_pdf(result["id"]))):
            st.image(image, width="stretch")
    with right:
        if result["disposition"] == "pay":
            st.success("## ✅ Pay\nEvery check passed.")
        else:
            why = "\n".join(f"- {explain(reason)}" for reason in result["reasons"])
            st.error(f"## ⛔ Do not pay\n{why}")
        for excerpt in result.get("raw", {}).get("_injection", []):
            st.code(excerpt, language=None, wrap_lines=True)
        st.subheader("Checks")
        st.dataframe(check_rows(result["reasons"]), hide_index=True, width="stretch")
        if "extraction" in result:
            st.subheader("What Apertus read")
            st.dataframe(field_rows(result["extraction"]), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()

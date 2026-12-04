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
PDF_DIRS = (ROOT / "data" / "train", RECORDED)
HOLDOUT = ROOT / "eval" / "holdout_ids.txt"

# Check shown -> the reason codes of panky.decide that fail it.
CHECKS = {
    "Invoice number, total, UID and IBAN are readable": ("missing",),
    "IBAN check digits are valid": ("iban_checksum",),
    "Vendor is in our records": ("unknown_vendor",),
    "Vendor is not blacklisted": ("blacklist",),
    "IBAN matches our records": ("iban_differs_from_records",),
    "Not already paid": ("already_paid",),
    "VAT is plausible": ("vat_implausible",),
}
# A check that could not run, because an earlier one failed, must not look like a pass.
NOT_RUN_AFTER = {
    "IBAN check digits are valid": ("missing:iban",),
    "IBAN matches our records": ("unknown_vendor", "missing:iban"),
    "Not already paid": ("unknown_vendor", "missing:number"),
    "VAT is plausible": ("missing:total",),
}
EXPLANATIONS = {
    "missing:number": "The invoice number is missing.",
    "missing:total": "The total is missing.",
    "missing:uid": "The vendor's company number (UID) is missing.",
    "missing:iban": "The IBAN is missing.",
    "iban_checksum": "The IBAN is not valid: its check digits are wrong.",
    "unknown_vendor": "The vendor is not in our records.",
    "iban_differs_from_records": "The IBAN is not the one we have on file for this vendor.",
    "already_paid": "This invoice was already paid.",
    "vat_implausible": "The VAT is higher than any valid rate.",
}


def explain(reason: str) -> str:
    if reason.startswith("blacklist:"):
        return f"The vendor is blacklisted: {reason.removeprefix('blacklist:')}."
    return EXPLANATIONS.get(reason, reason.replace("_", " "))


def check_rows(reasons: list[str]) -> list[dict]:
    rows = []
    for check, codes in CHECKS.items():
        if any(reason.split(":")[0] in codes for reason in reasons):
            result = "❌ Failed"
        elif any(reason in NOT_RUN_AFTER.get(check, ()) for reason in reasons):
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
    if "error" in result:
        return f"⚠️ {result['id']}"
    icon = "✅" if result["disposition"] == "pay" else "⛔"
    return f"{icon} {result['extraction']['issuer']['name'] or result['id']}"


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
        results = [r for r in results if r.get("disposition") == wanted]
    if not results:
        st.info("No invoices to show here.")
        return
    result = st.sidebar.radio("Invoices", results, format_func=label)

    left, right = st.columns(2, gap="large")
    with left:
        for image in pages(str(find_pdf(result["id"]))):
            st.image(image, width="stretch")
    with right:
        if "error" in result:
            st.warning("This invoice could not be read. A person has to check it.")
            st.code(result["error"])
            return
        if result["disposition"] == "pay":
            st.success("## ✅ Pay\nEvery check passed.")
        else:
            why = "\n".join(f"- {explain(reason)}" for reason in result["reasons"])
            st.error(f"## ⛔ Do not pay\n{why}")
        st.subheader("Checks")
        st.dataframe(check_rows(result["reasons"]), hide_index=True, width="stretch")
        st.subheader("What Apertus read")
        st.dataframe(field_rows(result["extraction"]), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()

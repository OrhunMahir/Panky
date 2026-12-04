"""Demo: one invoice on the left; the decision, its checks and the fields on the right.

uv run --group demo streamlit run app/demo.py

It shows saved results (logs/*_detail.jsonl, written by panky.run), so it needs no API key.
Without any, it falls back to the recorded invoices in app/recorded/.
"""

import pypdfium2 as pdfium
import streamlit as st
from results import check_rows, explain, find_pdf, load, result_files

ICONS = {"passed": "✅ Passed", "failed": "❌ Failed", "not checked": "➖ Not checked"}


def field_rows(x: dict) -> list[dict]:
    issuer, payment = x["issuer"], x["payment"]
    a = issuer["address"]
    address = [
        f"{a['street'] or ''} {a['house_number'] or ''}",
        f"{a['zip'] or ''} {a['city'] or ''}",
    ]
    values = {
        "Vendor": issuer["name"],
        "Address": ", ".join(
            part.strip() for part in [*address, a["country"] or ""] if part.strip()
        ),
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

    runs = result_files()
    if not runs:
        st.info("No results yet. Run: uv run python -m panky.run --split train --limit 20")
        return
    run = st.sidebar.selectbox(
        "Results", runs, format_func=lambda p: p.stem.removesuffix("_detail")
    )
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
        rows = [{"Check": c, "Result": ICONS[r]} for c, r in check_rows(result["reasons"])]
        st.dataframe(rows, hide_index=True, width="stretch")
        if "extraction" in result:
            st.subheader("What Apertus read")
            st.dataframe(field_rows(result["extraction"]), hide_index=True, width="stretch")


if __name__ == "__main__":
    main()

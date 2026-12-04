"""For the false refusals of the damaged-copy run (eval/robustness_degraded_dev100.md): which true values of the
fields behind each refusal are missing from today's OCR text, and does the upright/deskewed reading hold them?

    uv run python eval/reading_bench_fr.py
Prototype for docs/stream_d/B10_reading_ideas.md; dev (damaged copies) only.
"""

import sys
from pathlib import Path

sys.path.insert(0, "src")
sys.path.insert(0, "eval")
from evaluation.common import ground_truths
from evaluation.ocr_bench import TESTS, field_value, passes

# the false refusals and their reasons, copied from eval/robustness_degraded_dev100.md (main 132d120)
REFUSALS = {
    "doc-012a8d7faaf8": "vat_implausible:printed_vat",
    "doc-01923a4d70d5": "missing:number",
    "doc-04916c5389a0": "missing:uid vat_implausible",
    "doc-16d52538f5be": "vat_implausible:printed_vat",
    "doc-2176af276782": "missing:iban",
    "doc-26929a84e62e": "vat_implausible:printed_vat",
    "doc-29cc9b7acf52": "vat_implausible",
    "doc-31a9e4663d56": "vat_implausible",
    "doc-32adda4e9648": "vat_implausible",
    "doc-36cf221fc9e5": "vat_implausible:printed_vat",
    "doc-36ebc6c52d7c": "missing:uid missing:number",
    "doc-3930c9d3cd8b": "missing:iban vat_implausible",
    "doc-3932ad008ce0": "missing:uid",
    "doc-4279dcd054e1": "missing:uid",
    "doc-463d725f31d5": "vat_implausible",
    "doc-556c87eec7cd": "missing:uid missing:iban vat_implausible:printed_vat",
}
FIELDS = {
    "number": ["number"],
    "uid": ["issuer.uid"],
    "iban": ["payment.iban"],
    "vat_implausible": ["subtotal", "total"],
}
ROOT = Path("eval/cache/reading_bench/degraded")


def main() -> None:
    truths = {t.id: t for t in ground_truths()}
    tests = dict(TESTS)
    rows = []
    for invoice_id, reasons in REFUSALS.items():
        texts = {v: (ROOT / v / f"{invoice_id}.txt") for v in ("base", "orient")}
        if not all(p.exists() for p in texts.values()):
            continue
        texts = {v: p.read_text() for v, p in texts.items()}
        needed = sorted(
            {f for r in reasons.split() for k, fs in FIELDS.items() if k in r for f in fs}
        )
        status = {}
        for name in needed:
            value = field_value(truths[invoice_id], tests[name])
            if value is None:
                continue
            status[name] = "".join(
                "Y" if passes(name, value, texts[v]) else "n" for v in ("base", "orient")
            )
        rows.append((invoice_id, reasons, status))
    recoverable = 0
    for invoice_id, reasons, status in rows:
        fixed = all(s[1] == "Y" for s in status.values())
        missing_now = any(s[0] == "n" for s in status.values())
        recoverable += fixed and missing_now
        print(f"| {invoice_id} | {reasons} | {', '.join(f'{k} {v}' for k, v in status.items())} |")
    print(
        f"{len(rows)} refusals checked; {recoverable} have a needed value missing from today's text "
        f"and present in the upright reading"
    )


if __name__ == "__main__":
    main()

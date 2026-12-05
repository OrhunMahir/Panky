from pathlib import Path


def rep(path, old, new):
    p = Path(path)
    t = p.read_text()
    assert t.count(old) == 1, (path, t.count(old), old[:70])
    p.write_text(t.replace(old, new))


R = "technical_report.md"
# section 2, pipeline diagram
rep(R, """        │  vision_codes.py:   codes and amounts from the transcription reading where the OCR answer has a value
        │                     and check digits pass; names, street, city and dates stay from the OCR readings""",
    """        │  vision_codes.py:   codes and amounts from the transcription reading where the OCR answer has a value
        │                     and check digits pass; names, street and city stay from the OCR readings, and so do
        │                     the dates unless they break the payment terms and the transcription's keep them (C12)""")
# section 4.5: the second C12 row (PR #77)
rep(R, """| Qwen3-VL-4B (4-bit, laptop) as a third opinion""",
    """| C12: fields as the page prints them (`decide.corrected`): a payment reference wrapped over two lines, a city slip or lost accent, a postcode read as the city, the final dot of a name | the classes of the holdout's field errors, opened on 5 Dec: small-OCR holdout extraction 0.9953 → 0.9992, dev unchanged, train 400: 0 decisions | 0 fields with the vision reading (1 reference without it) | Kept |
| Qwen3-VL-4B (4-bit, laptop) as a third opinion""")
# section 4.5: how C12 was found (PR #77)
rep(R, """and does not touch the invoice C10 and C11 decide differently. Its public 1.00000 is not used as evidence for it.""",
    """and does not touch the invoice C10 and C11 decide differently. Its public 1.00000 is not used as evidence for it.

C12 came from the same kind of count. A census of value formats on the C11 answers, next to the same counts on
the training answers (check digits, number shapes, empty fields on paid invoices, postcodes, VAT ratio classes,
payment terms), showed one thing train never does: 1 of 200 answers whose two dates break the payment terms
(train 0 of 400). The rule that mends such dates already existed between the OCR readings; C12 lets the fourth
reading mend them too, and it was checked on labelled data only (table above). Its evidence and the proposal to
take it in place of C11, whatever its public score, were written in `submissions/MANIFEST.md` before its one
upload (Kaggle 59374624, public 1.00000).""")
# section 9
rep(R, """invoice hides. It is therefore never used for names, addresses or dates, never fills an empty field, and never""",
    """invoice hides. It is therefore never used for names or addresses, for dates only when the OCR dates break the
  payment terms and its own keep them (C12), never fills an empty field, and never""")

# the PDF source
C = "docs/deliverables/content.py"
rep(C, """where their check digits pass; names, streets and dates stay as the OCR printed them, typos included.</p>""",
    """where their check digits pass; names and streets stay as the OCR printed them, typos included, and so do the
dates, unless they break the vendor's payment terms and the transcription's keep them.</p>""")
rep(C, """<li><b>The vision model corrects typos and could fill in a hidden field</b>, so it never sets names, addresses or dates,
never fills an empty field and never decides.""",
    """<li><b>The vision model corrects typos and could fill in a hidden field</b>, so it never sets names or addresses,
sets dates only when the OCR dates break the payment terms and its own keep them, never fills an empty field and
never decides.""")
print("ok")

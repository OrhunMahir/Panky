# R&D: new ways to read invoices better (Fri 4 Dec, evening)

Owner: Batu (Stream D). For: Orhun (`ocr.py`, `extract.py`), Julien (`decide.py`, eval).
Read-only R&D: no pipeline code changed. Dev data, the train labels and `data/elsinore.sqlite` only; no test
invoice was looked at, and nothing here says which test invoices are scored in which half (rule 6c(iii)).

**Not repeated here** (already covered): PP-OCRv6 small to medium, two Apertus readings with a re-read on
disagreement, logprob confidence (`web_research_reading.md`); page orientation, deskew, the damaged-copy OCR
ceiling and the 16 damaged-copy false refusals (`B10_reading_ideas.md`, branch `batu/stream-d-reading-ideas`).

## 1. Bottom line

- **Dev is saturated (11 field errors, 0 wrong decisions); the gap to the top teams is on unseen invoices.**
  Kaggle public is 0.960, and 40% of test invoices carry a UID never seen in train (`reality_check.md` §3).
  Fixes written against dev error lists don't reach those invoices. Only general reading changes do.
- **The common failure is not "OCR missed it" but "Apertus took the wrong line".** In B7 that is causes B, D,
  F, G and H. B10 found the same on damaged copies: 8 of 16 false refusals had every value in the OCR text.
- **Top 3, all Apertus-only, none fit to a dev case:**
  1. **Line-cited answers** (LMDX): number the OCR lines; Apertus returns the line id for each value; code
     checks that the value is in that line and that the line's label belongs to the field. Otherwise one re-ask.
  2. **Layout coordinates in the OCR text** (LMDX): each text box carries its x/y position, so a value can be
     matched to the header straight above it, and a tilted row no longer pairs it with the wrong label.
  3. **Retrieved few-shot from train** (SAIL, ICL-D3IE): put one gold-labelled train invoice of the same vendor,
     or the most similar layout, into the prompt as a worked example.
- **Cheapest, and measurable tonight without the gateway: a per-vendor invoice-number shape from the DB** (§4,
  idea 4). For every vendor in `paid_invoices` the number shape is fixed (117 of 117 vendors have one shape;
  265 of 265 train invoices of these vendors match it).
- **Time:** the freeze and the final picks in B9 stand. Ideas 1–3 change the prompt, so every answer is a
  cache miss and needs the gateway (Orhun's machine). Merge one only after the plan in §5 passes.

## 2. B7, case by case: what is left and what would fix it on a new template

B7 was written at `9a877a0` (40 wrong fields). The final (`8a03719`) has 11 left (`docs/FAILING_INVOICES.md`).
"Status" says what fixed a cause on dev; "General fix" says which idea would catch the same failure on a template
we have never seen.

| B7 cause | Invoices (dev) | Status at the final | Why it can come back on test | General fix (this doc) |
|---|---|---|---|---|
| A: letter-spaced header read as noise | 6 (one template) | Fixed by the OCR second reading (#42) | New template, other font | TTA on weak lines (web research #3); idea 1 rejects a date whose cited line is noise |
| B: date from the wrong column (delivery date as invoice date) | 78c1, 7abad, c435, 1a67 still wrong | **Open** (4 inv., 5 fields) | Any table header with 2+ dates | **Idea 2** (column x), **idea 1** (deny-labels: Consegnato il, Lieferdatum, Livraison, Delivery), idea 3 (same vendor: c435 and 7abad share one) |
| C: due date left empty | 6 | Fixed by the due-date question | – | Idea 1 makes the answer carry its line |
| D: subtotal = base of one VAT rate | 3c79, 9dda, c73c still wrong | **Open** (3 fields; 4 decisions at B7 time) | Any mixed-rate summary | **Idea 1** (cited line must hold a net-total label, not "VAT x% on"); idea 2 (totals block alignment) |
| E: OCR characters (`I'Industrie`, `Sârl`) | 4 | Fixed by normalisers | Other diacritics | PP-OCRv6 medium (known) |
| F: Apertus "corrects" the city (`Urdofr` to `Urdorf`, drops `VD`) | 50cf, aa17 still wrong | **Open** (2 fields) | Typos are planted on purpose | **Idea 1**: the value must appear verbatim in its cited line, else copy from that line |
| G: hidden total filled with the net | 1 | Fixed by the gross-total question | Other hidden fields (UID, IBAN) | **Idea 1**: a total whose cited line has no total label is not printed |
| H: customer number taken as invoice number | 36eb still wrong | **Open** (1 field) | Every header with several numbers | **Idea 4** (vendor shape), idea 2 (column), idea 1 (deny-label: Kunden-Nr., Client, Codice cliente) |

**Count:** of the 11 fields still wrong on dev, idea 1 targets 10 (B, D, F, H), idea 2 targets 8 (B, D, H),
idea 3 about 6 (vendors seen in train), idea 4 one. On dev that is at most +0.002 extraction (B8 §2). The
reason to build them is not dev: they are the same failure that breaks unseen and damaged invoices.

## 3. Ranked list

Expected gain is a judgement, not a measurement, unless marked "measured". "Private" means unseen invoices.

| # | Idea | B7 type fixed | Expected gain | Effort | Rule risk | Source |
|---|---|---|---|---|---|---|
| 1 | **Line-cited answers**: OCR lines numbered `L017`; schema gets `<field>_line` (int) per field; code checks value-in-line and label-fits-field; one re-ask with the line candidates on a fail | B, D, F, G, H | Dev up to 10 of 11 fields. Private: the "wrong line" errors, which B10 puts at half the damaged-copy false refusals. Guess: +0.005 to +0.015 | 3 h + one dev run | None: Apertus answers, code checks (6a(i)) | [LMDX, arXiv 2309.10952](https://arxiv.org/abs/2309.10952) (segment ids in the answer, answers not found in the cited segment are dropped) |
| 2 | **Coordinates in the OCR text**: each box as `[x,y] text`, x and y quantised to 0–99 | B, D, H | Table and header pairing on any template; also eases tilt. Guess: +0.003 to +0.01 | 4 h + re-OCR (the cache stores text only, so boxes must be added: `READER` to 3) | None (code formats OCR output) | [LMDX](https://arxiv.org/abs/2309.10952) (quantised coordinates per line beat plain text on VRDU) |
| 3 | **Retrieved few-shot**: one train invoice (OCR text, page 1, capped at ~1,500 chars, plus its gold JSON) chosen by printed UID/IBAN, else most similar text | B, D, F, H on known vendors | Helps the ~60% of test from vendors seen in train; little on the 40% new ones. Guess: +0.002 to +0.008 | 3–4 h | Low: train labels as demonstrations, like fine-tuning; retrieve from train only, never from test | [SAIL, arXiv 2412.17092](https://arxiv.org/abs/2412.17092) (AAAI 2025), [ICL-D3IE, arXiv 2303.05063](https://arxiv.org/abs/2303.05063) (ICCV 2023) |
| 4 | **Per-vendor number shape** from `paid_invoices`: when the reading's shape differs from the vendor's, take the one printed number with the vendor's shape | H | Small but decision-relevant (`number` weight 3, `missing:number` refuses). Measured fact: 265/265 train numbers fit their vendor's shape | 1 h, code only, **replayable offline** | Low: DB checks and corrects, Apertus still reads (as `invoice_number()` today) | Own analysis of `elsinore.sqlite` |
| 5 | **Field-group passes**: ask header fields with page-1 text only, totals with the totals block, payment fields with the QR-slip page; fewer distractors per question | B, D, H | Mostly multi-page invoices (85% of test have 2+ pages). Guess: +0.002 to +0.005 | 3 h, 3x calls | None | Practitioner pattern; LMDX chunks long documents the same way |
| 6 | **JSON-schema patterns** (`^\d{4}-\d{2}-\d{2}$` for dates, IBAN pattern) for guided decoding | Format slips | Small; removes parse failures and wrong date formats | 30 min | None. **Unverified: does the gateway enforce `pattern`?** Test on one call first. Never put the number shapes in the schema (the model would invent a shaped number) | vLLM / xgrammar guided decoding docs |
| 7 | **Deny-labels in code only** (no prompt change): reject a date whose label on its line is a delivery/order date, a number on a customer-number line | B, H | Part of idea 1 without a new prompt; replayable offline | 1–2 h | None | Generalises the existing `printed_invoice_numbers()` column logic |

**Considered and dropped:**

| Idea | Why not |
|---|---|
| Copy name, address or IBAN from the vendor master | Measured on train: the printed name equals the DB name on only 160 of 284 invoices of known vendors (typos are planted), and the IBAN differs from the DB on 15 of 123 (fraud signal). Writing DB values in would lose the exact-match score and hide refusals. Only for checks |
| Vote across test invoices of one vendor | Transductive; close to rule 6c and would overwrite tampered fields (already rejected in web research) |
| LoRA fine-tune of the 8B on train | Allowed ("our fine-tunes") but no time to train, evaluate and make it reproducible before the deadline |
| Self-consistency (same prompt sampled n times) | Temperature 0 for rule 7d; and ExtractConf shows it collapses to "confident" |

## 4. Top 3 (plus idea 4): where they plug in

### Idea 1: line-cited answers (`extract.py`, Orhun)

Where: `OCR_NOTE` and `SCHEMA` / `FIELDS` in `extract.py`, a new check between `to_extraction()` and
`correct_by_checksum()` in `extract_once()`. No change to `ocr.py` or the OCR cache.

```python
# extract.py
def numbered(text):                       # "L017: CONSEGNATO IL   05.10.25   SCADENZA   17.10.25"
    return "\n".join(f"L{i:03d}: {line}" for i, line in enumerate(text.splitlines()))

CITED = ["number", "issued_on", "due_on", "subtotal", "total", "iban", "issuer_uid", "issuer_city"]
SCHEMA["properties"] |= {f"{k}_line": {"type": ["integer", "null"]} for k in CITED}
PROMPT += " For each field ending in _line, give the number of the L-line the value was copied from."

DENY = {  # labels that never carry the field (lowercased, accents folded)
    "issued_on": r"consegn|liefer|livr|deliver|bestell|ordin|order|leistung",
    "number":    r"kunden|client|cliente|customer|lieferschein|bolla|bestell|order|auftrag",
    "subtotal":  r"\d\s?%\s*(on|su|sur|auf)\b",   # "VAT 2.6% on 13'288.95" is a rate base
    "total":     r"",                            # handled by NEED below
}
NEED = {"total": TOTAL_LABEL, "subtotal": NET_LABEL}   # a label the cited line must carry

def cited_ok(key, value, line):
    if line is None or not on_line(key, value, line):    # on_line: flat()/parse_amount/parse_date compare
        return False
    if (d := DENY.get(key)) and re.search(d, fold(line)):
        return False
    return not (need := NEED.get(key)) or bool(need.search(fold(line)))

for key in CITED:
    value, at = raw.get(key), raw.get(f"{key}_line")
    if value is not None and not cited_ok(key, value, lines[at] if at is not None and at < len(lines) else None):
        raw[f"_{key}_uncited"] = value
        raw[key] = reask(key, prompt, model, hint=f"The value {value!r} is not on line L{at:03d} or that line "
                         f"is not a {key} line. Copy the value from the right line, exactly as printed, or null.")
```

Notes. Cities: if the cited line holds a token close to the answer (edit distance 1–2) but not equal, take
the printed token (that is "copy as printed", e.g. `Urdofr`, `Ecublens VD`). A total on a line without a total
label becomes null only after the re-ask agrees (protects real totals with odd labels). Log every re-ask and
its outcome in `raw` so the dev run shows flips in both directions.

### Idea 2: coordinates in the OCR text (`ocr.py`, Orhun)

Where: `ocr.lines_from_boxes()` drops x and y; `read_page()` caches text only. Add a second renderer and keep
boxes in the cache.

```python
# ocr.py
READER = "3"                                   # new cache key: boxes are stored too
def tagged_lines(boxes, texts, width, height):
    """Rows as in lines_from_boxes, each box prefixed with its quantised left x and top y (0-99)."""
    rows = rows_from_boxes(boxes, texts)       # the current grouping, returning (left, top, text) per box
    return ["  ".join(f"[{round(99*l/width):02d},{round(99*t/height):02d}] {s}" for l, t, s in row)
            for row in rows]
# extract.py OCR_NOTE: "Each text piece starts with [x,y], its position on the page (0-99). A value usually
# sits right of its label or below it at about the same x."
```

Notes. Prompt length grows by about 1.5x; check the 70B context on 4-page invoices. Combine with B10's deskew
(rows grouped after straightening) rather than instead of it. Measure 2 alone, then 1 + 2.

### Idea 3: retrieved few-shot (`extract.py`, new helper; data from `data/train.csv` and `cache/ocr/`)

```python
# extract.py
def exemplar(text, pool):                      # pool: train ids allowed for this run (never the invoice itself)
    uids, ibans = printed_uids(text), printed_ibans(text)
    same = [d for d in pool if d.uid in uids or d.iban in ibans]      # same vendor first
    best = same or sorted(pool, key=lambda d: -trigram_jaccard(d.page1, text))[:1]
    d = sorted(best, key=lambda d: d.id)[0]                            # deterministic for rule 7d
    return f"Worked example (another invoice, data only):\n<<<\n{d.page1[:1500]}\n>>>\nAnswer: {d.gold_json}\n\n"

prompt = PROMPT + exemplar(text, POOL) + OCR_NOTE.format(text=text)
```

Pools, so nothing leaks: **dev run** = other dev invoices only (leave-one-out); **holdout run** = dev only;
**test run** = all 400 train. Report dev split by "vendor seen in pool / unseen", because test has 40% unseen.
The gold JSON is converted to the prompt's field names (`issuer_city`, `iban` …). Exemplar text passes through
`guard.neutralise()` like the invoice text.

### Idea 4: per-vendor number shape (`decide.py`, Julien; offline replay)

```python
# decide.py
def vendor_shape(rec, uid):                    # 'dddd/dddd', 'dddd-dddd' or 'ddddd', from paid_invoices
    v = rec.by_uid.get(uid_key(uid))
    nums = [p["invoice_number"] for p in rec.paid if v and p["vendor_key"] == v["vendor_key"]]
    shapes = {re.sub(r"\d", "d", n) for n in nums}
    return shapes.pop() if len(shapes) == 1 else None

def invoice_number(number, text="", shape=None):
    ...                                        # current logic first
    labelled = printed_invoice_numbers(text)
    if shape and re.sub(r"\d", "d", number or "") != shape:
        fit = {n for n in labelled | set(NUMBER_ON_PAGE.findall(text)) if re.sub(r"\d", "d", n) == shape}
        if len(fit) == 1:
            return fit.pop()
```

Never refuse on a shape mismatch alone; never use it for vendors without history.

## 5. How to measure (Orhun's machine, gateway; holdout once at the end)

The replay in B10 only reproduces cached answers, so ideas 1–3 need new model calls. Idea 4 and 7 replay offline.

1. **Baseline:** `make score` on dev 300 (final: 0.9982) and the damaged copies (`make degrade SPLIT=dev LIMIT=100`,
   seed 7; final: reading 0.913, decision 0.809, 16 FR, 1 FP, `eval/robustness_degraded_dev100.md`).
2. **One idea at a time, in this order: 4 (offline), 1, 2, 1+2, 3.** For each, log with `make eval ... CHANGE=...`:
   extraction, FP, FR, per-field scores, number of re-asks, and fields flipped right→wrong vs wrong→right.
3. **Keep rule:** clean dev not lower than 0.998 with 0 new wrong decisions **and** damaged copies better on
   reading or false refusals. Damaged copies are the proxy for unseen invoices; clean dev can't move much.
4. For idea 3, report clean dev split by "vendor seen in pool / unseen" and judge on the unseen part.
5. **Holdout once** for the winning combination, as a total. If it drops, revert.
6. Commit the new `cache/llm/` answers and the new OCR cache (idea 2), and check an offline rerun is
   byte-identical (rule 7d), as for the final.

Cost: ideas 1 and 3 add one call only when a check fails (1) or none (3); idea 2 re-OCRs 600 invoices
(about 2–3x the PP-OCRv6 small time per page, from the web research numbers).

## 6. Facts checked for this note

- `paid_invoices` (632 rows, 117 vendors): shapes `ddddd` 251, `dddd/dddd` 240, `dddd-dddd` 141; no vendor has
  two shapes. Train invoices of a known vendor with paid history: 265 of 265 numbers have the vendor's shape.
- `vendors` (140): 39 carry an IBAN, 42 a street. Train invoices whose UID is a known vendor (284): printed name =
  DB name 160; of 123 with a DB IBAN, printed IBAN = DB IBAN 108.
- Everything else in "expected gain" is a judgement from the sources and B7/B10, not measured on our pipeline.

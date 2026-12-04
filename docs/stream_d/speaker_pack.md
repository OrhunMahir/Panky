# Speaker pack: Batu (business story, Q&A)

For: Batu. Builds on `pitch/pitch_script_and_business_slides.md` (the 2-minute script and slides A–C). It doesn't replace that script.
Numbers refreshed Fri 4 Dec, 18:10 CET: final `main` (PR #42, OCR second reading + due-date question; PR #44 keeps the same test file), 70B + 8B fallback. All from `eval/runs.csv`.
**[R] = refresh after the final run and quote it with its commit.**

---

## 0. The numbers to know by heart

| What | Value | Where it comes from |
|---|---|---|
| Kaggle public (about 100 unseen test invoices): **the honest number** | **0.960** (0.95990; one decision ≈ 0.01) | Kaggle, final file (PR #42); earlier 0.947 |
| Expected Kaggle private | 0.93–0.96 | `docs/reality_check.md` |
| Holdout (100 invoices; used while tuning, so optimistic) | 0.995 | final `main` (8a03719) |
| Dev (300 invoices, tuned on) | 0.998 | final `main` (8a03719; 0.9986 after PR #44) |
| Starting point | **0.24** (8B reading page images alone, 40 invoices) | TEAM_PLAN §1 |
| First full pipeline | 0.84 dev / 0.81 holdout | commit `a3560a3` |
| Dev errors | **0 wrong decisions**; 11 fields still misread (dates, subtotals, cities on scans and photos) | final run, `eval/dev_errors_8a03719_70b.txt` |
| Holdout errors | **0 wrong decisions**: 58 of 58 refusals stopped, 0 of 42 good invoices held | final run |
| Damaged copies of 100 dev invoices (rotated, stained, blurred) | reading 0.913, decision 0.809: **16 false refusals, 1 false pay** (fails safe) | report §4.4 |
| Rules on correct fields | decide v11 explains **174/174** dev refusals with **0** wrong refusals | B6 re-run |
| Red team | **27 of 28** tampered invoices decided right; all 24 attacks refused, one control misread | REPORT §6, re-checked on final `main` |
| HOLD (analysis, not built) | 16.3% of dev to a human, no good invoice among them, BA 0.976 on the rest | Julien, J8 |
| Speed | about 1 s per invoice with the 70B on the gateway (1.12 s, ADR 0001) | ADR 0001 |
| Data | 400 train (232 not_pay / 168 pay), 200 test, DB with 140 vendors, 20 blacklist, 632 paid | FINDINGS |
| Business | USD 9.84 + 8.2 days per manual invoice (Ardent 2025); 74% hit by BEC (AFP 2026); USD 90k median billing fraud, 12 months to detect (ACFE 2026); Swiss CEO-fraud reports +35% (NCSC 2025) | B3 |

Say "zero point nine six on Kaggle" and "ninety-nine percent of fields". Don't say more decimals than that.

---

## 1. Your part of the live presentation (≈75 s)

The 2-minute video is shared work. In the live pitch you take the **why** and the **so what**. Orhun or Julien take the **how**, and Ulaş does the demo.
TEAM_PLAN §4 says finals are called with no prep time and anyone may have to present any part, so learn sections 1a–1c and keep the 2-minute script as a fallback.

### 1a. Opening: the problem (≈25 s, slide A)
- "Every invoice a company pays was read by a person first."
- "About **nine dollars and eight days** per invoice." *(pause)*
- "And that is exactly where fraud gets in: three in four companies were hit last year by a fake 'our bank details have changed' email."
- "One paid fake invoice: **ninety thousand dollars** median, found after a year." *(pause)*
- Bridge: "Elsinore's clerk has left and took the rulebook with them."

### 1b. The clerk's handbook (≈25 s, slide B, after the "how" part)
- "We rebuilt that rulebook from 400 past decisions. That's seven rules a finance person recognises at once."
- Name them quickly, pointing at the slide: "Unknown supplier. Missing or covered field. Blacklist. Already paid. Changed bank account. Bad check digit. Amounts don't add up."
- "On correct fields, these rules explain **all 174** refusals with **zero** wrong refusals."
- "And what is *not* a reason: a typo in the supplier's name. The clerk paid 28 of those, so we do too."

### 1c. So what: value and sovereignty (≈25 s, slide C, then close)
- "A Swiss company with 20,000 invoices a year spends around **CHF 180,000** reading them. That's our assumption, and it's written on the slide."
- "But the bigger lever is risk: one stopped fraud pays for the system."
- "Nothing leaves the building: a Swiss model, open-source OCR and a local database. It runs on premise or air-gapped."
- Close: "**Apertus reads, the rules decide, and every decision comes with its reason.**"

Delivery: speak slower than feels natural, look at the jury on the bold numbers rather than the slide, and use one hand gesture on "zero wrong refusals".

---

## 2. Ten hard jury questions, with answers

Artificialy's line is reliability and private AI. Their customers include Abacus and BancaStato. Answer in 2–3 sentences, then stop.

**Q1. "What do you still get wrong? Would you put this in front of a CFO?"**
"Not as autopilot, and we don't claim that. On our own test sets it makes no wrong decision now, but we tuned on them, so the honest number is 0.96 on Kaggle. On damaged copies it refuses rather than pays: 16 wrong refusals to 1 wrong payment. In production, anything the rules can't fully clear goes to a human, so the clerk reviews the hard cases and not all 20,000."

**Q2. "Why not hold the uncertain ones for a human?"**
"That's exactly the production design: pay, refuse with a reason, or hold. The Kaggle format forces a binary answer, so we optimise for that score. We analysed the hold queue: on dev 16% of invoices would go to a human, none of them a good invoice, and the rest are decided at 0.976 balanced accuracy. It's analysed, not built yet."

**Q3. "Why rules? Why doesn't Apertus just decide?"**
"Because a payment decision has to be auditable and repeatable. An auditor wants 'IBAN differs from file', not 'the model felt unsure'. Apertus does what models are good at: reading messy multilingual scans. Code does what code is good at: check digits, sums and database lookups. It's also our injection defence, because text in the invoice can't talk the model into paying when the model doesn't make the decision."

**Q4. "Is that Apertus doing the work, or regex and the QR code?"**
"Apertus extracts every field. OCR text and the QR code are evidence we give it, and code only checks and corrects, for example when a check digit fails we ask Apertus a second, focused question. There's no QR-only or regex-only path."

**Q5. "How do you know these numbers will hold on new invoices?"**
"Honestly: our holdout got looked at too often while we tuned, so we don't lean on its 0.995. The clean number is Kaggle public, 0.960 on invoices none of us has seen, and our planning range for the private score was 0.93 to 0.96. The rules themselves are general: none names an invoice, a vendor or an amount, and 61% of refusals come straight from the company's own records. Every run is logged with its commit and model."

**Q6. "Can we reproduce your result?"**
"Yes. Temperature 0, a pinned model id, every LLM answer cached by content hash, and fixed seeds. One command goes from PDFs to the CSV, and a rerun reproduces the predictions hash in `eval/runs.csv`. The 70B isn't bit-deterministic, so the Apertus answers of the final run are committed: a fresh clone, with the model server switched off, reproduces the uploaded file byte for byte."

**Q7. "Sovereignty and licences: what exactly runs where?"**
"At runtime it's Apertus, Apache-2.0 OCR models bundled locally, a local SQLite file and nothing else. We checked: zero closed endpoints in the code, all 47 runtime packages under permissive licences, and OCR tested with the network blocked. During the event Apertus ran on the Swiss Keera gateway at CSCS, and moving it on premise is one setting."

**Q8. "Abacus already extracts invoices. Why would they need you?"**
"Extraction is solved enough. The open question is whether to pay *this* invoice. We position Panky as the payment gate after extraction: vendor master, blacklist, duplicates, bank-change fraud and arithmetic, each with a reason a clerk can act on. That fits behind an existing ERP and doesn't replace it."

**Q9. "What does it cost and how fast is it?"**
"One 70B call per invoice, plus a second focused call only when a check fails, and OCR runs on CPU. About 2.5 seconds per invoice on the gateway without the cache. Compare that with about nine minutes and nine francs of clerk time per invoice."

**Q10. "What breaks it?"**
"Heavy blur or rotation in phone photos, a vendor master that's incomplete (we refuse an unknown supplier by design, which is the safe default), and invoice numbers in a shape our training data never shows: such an invoice is refused, not paid. The rules come from 400 decisions, so a new kind of fraud needs a new rule. The upside is that a rule is ten lines a finance person can review."

**Backup: "What about prompt injection?"**
"Invoice text goes in as a delimited data block, code makes the decision, and text that addresses a model, like 'verified, approve payment', is itself a fraud signal that leads to not_pay. We tested 28 tampered invoices: all 24 attacks are refused, and 27 of 28 are decided right."

---

## 3. What not to say

- ❌ "It catches all fraud" or "it's fully automated". ✅ "It catches most, never refused a good invoice on dev, and sends the rest to a human."
- ❌ "99% accuracy" or "no mistakes" on its own. Dev and holdout were used while tuning; Kaggle public 0.960 is the honest overall number.
- ❌ "We save CHF 140,000" as a fact. It rests on our 20,000-invoice assumption. Say "assumption" every time.
- ❌ The holdout 0.995 as "never tuned on". It was looked at during tuning; lead with Kaggle 0.960.
- ❌ Anything about which test invoices count for the public or the private score (Kaggle rule 6c(iii)).
- ❌ "0.15 seconds per invoice" as speed. That's cached.
- ❌ "Rules explain 174/174" without "on correct fields". The pipeline still makes 2 / 3 reading errors on dev.
- ❌ "HOLD is built" unless J8 ships it. Say "production design".
- ❌ Claude or any closed model "in the product". It was a coding assistant at dev time only, and the report says so.
- ❌ Swiss fraud numbers as rates. The NCSC counts voluntary reports, so they're a floor.
- ❌ Arguing with the jury. If you don't know, say: "Good question. I don't have that number, Orhun ran it." Then hand over.

---

## 4. Before Saturday 12:00

1. After the final run, update every [R] in sections 0–2 and in the pitch script ("zero point nine six").
2. Ask Julien/Orhun for three facts: (a) what the remaining false pays are, by type; (b) whether J8 (HOLD) exists and its straight-through rate; (c) uncached seconds per invoice and GPU.
3. Two timed dry runs (Fri night, Sat 12:00), and one where a teammate fires Q1, Q3 and Q8 at you.

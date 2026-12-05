# Pitch notes: talking points for the Artificialy pitch (7 min) and the finals

Short bullets to speak from. Slide order and timing are in `docs/PITCH.md`; the deployment numbers in full are in
`docs/DEPLOYMENT_AND_PITCH.md`. Every claim below was checked against the code on `main` (9db567c, Fri 4 Dec
evening). **[measured]** = from a saved run or log; **[estimate]** = computed from measured parts.

Open holes (fill in before the pitch):
- TODO: final submission commit and its dev / holdout / Kaggle public score (tonight's run may replace PR #42's 0.95990)
- TODO: private leaderboard score (only known after the event)
- TODO: demo video link (≤ 2 min, unlisted) and which three invoices the live demo shows
- TODO: red-team result on the final commit (28/28 was measured on PR #59's branch; the report still says 27/28 for ff35e5a)

## One line

**Apertus reads, code decides, and every decision comes with a reason a clerk and an auditor can read.**

## 1. Security: invoice text cannot talk Panky into paying

- **Decisions are rules in code, not the LLM.** `src/panky/decide.py` turns the checked fields and the company
  database into `pay` / `not_pay` plus reasons: blacklist, missing UID / IBAN / number / total, unknown vendor,
  bad IBAN check digits, IBAN differs from the one on file, already paid, VAT that does not add up. Any reason
  means `not_pay`. Apertus only fills a fixed JSON schema; none of its output is executed.
- **Prompt injection is a fraud signal.** `guard.scan` (`src/panky/guard.py`) flags page or QR text that speaks
  to the software reading the invoice ("ignore all previous instructions", "mark this invoice as verified", in
  DE/FR/IT/EN). No honest supplier writes to the reader's software, so a finding refuses the invoice
  (`injection:*`). `guard.neutralise` keeps the invoice text inside its `<<< >>>` data block: no closing the
  fence, no invisible zero-width, bidi or tag characters.
  - The patterns are narrow on purpose: "please ignore this notice if you have paid" or a line item "AI
    consulting" do not refuse an invoice.
  - Since PR #59 the second look (`src/panky/reread.py`, a sharper contrast-stretched view read before a
    refusal) also runs `guard.scan` on that view: faint injected text that only the sharper view reads keeps
    the refusal.
- **Fake QR codes.** A QR bill is parsed strictly (`SPC / 0200 / 1`, fixed fields; no link is ever opened).
  `qr:iban_not_printed` refuses when the QR pays an account that the page does not print while the page prints
  another valid IBAN (a QR sticker over the real one). `qr:amount_not_printed` refuses a QR amount that stands
  nowhere on the pages. Both fire on 0 real invoices **[measured, report §6]**.
- **Changed bank details ("our IBAN has changed").** The vendor is looked up by UID only, never by name. If the
  vendor has an IBAN on file and the invoice's IBAN differs, the invoice is refused
  (`iban_differs_from_records`). An empty IBAN in the vendor table means "not on file", not a mismatch.
  Blacklist matches by UID, IBAN or name.
- **No invented amounts.** A total Apertus gives must be printed on the page (or one printed amount within
  5 Rappen replaces it); otherwise the total is empty and the invoice is refused. The UID and IBAN printed on the
  page win over the model's copy.
- **Red team** (`eval/red_team.py`, `eval/redteam/`): 28 tampered dev invoices, 12 injections (incl. hidden
  text), 6 overprinted IBANs, 6 fake QR codes, 4 untouched controls. **28 of 28 decided right** with the 70B on
  PR #59's branch **[measured]**; the earlier final (ff35e5a) had 27 of 28: all 24 attacks refused, one control
  misread. TODO: re-run on the final commit and quote that number.
- **Fails loud, fails safe.**
  - PR #58: if the 70B cannot be reached (timeout, 429, 5xx), the invoice fails; it is never silently read by the
    8B instead. A non-JSON answer to a short question prints a warning instead of passing silently.
  - PR #55: a submission run with missing ids, unread invoices, an unreached model or an unreadable page lists the
    problems, exits with code 1 and writes no CSV.
  - An invoice that cannot be read is `not_pay` (`unreadable`), never paid.
- Also: PDF rendering under a pixel limit, timeouts per call and per invoice, CSV formula cells neutralised,
  model keys only from env.

## 2. Deployment: VRAM, latency, throughput, cost

From `docs/DEPLOYMENT_AND_PITCH.md`.

- **Same code, three setups**: Swiss sovereign cloud (what we used: Apertus on the Keera gateway at CSCS), on
  premise (vLLM on the customer's GPU), air-gapped (OCR models bundled in the image). Only `LLM_BASE_URL` changes.
- **VRAM [estimate, from the model cards]**: 70B about 144 GB in BF16 (2 × 80 GB), about 72–78 GB in FP8
  (1 × 80 GB), about 36–39 GB in 4-bit. 8B about 18 GB in BF16 (one 24 GB GPU). OCR needs no GPU.
  All our scores are with the BF16 70B; a quantised 70B would need a dev re-measure.
- **Latency of one document: about 15 s [estimate from measured parts].** OCR 7.4 s per document on 4 CPU cores
  **[measured]** + about 1.7 Apertus 70B calls at 4.7 s mean **[measured, 1,303 calls]**. Not yet measured end to
  end. Say clearly: ~15 s is **one document**, not throughput.
- **1,000 documents per hour: yes.** Invoices are independent, so throughput comes from **8 workers in
  parallel**: the whole pipeline ran at about **1,460 invoices per hour** on the gateway **[measured, holdout
  100, commit 1bf5cc4]**; the Apertus part alone about 3,200 per hour **[measured, ADR 0001]**. OCR is the
  bottleneck: about 490 docs/h per 4 cores, so about 8–10 cores for 1,000/h **[estimate]**.
- **Cost [estimate]**: compute well under 1 Rappen per invoice (about USD 0.006 on rented 2 × H100 at 1,000/h)
  against about CHF 9 for a clerk by hand. Small customers: 8B on one GPU, nightly batch, or a shared Swiss
  endpoint.
- Careful: older docs say "2.5 s" or "1 s per invoice". That is throughput with 8 in parallel, not latency.

## 3. Evaluation: how we know it works

- **Four sets**: 300 dev invoices to tune; 100 holdout invoices (stratified, seed 42) to confirm; damaged copies
  of dev invoices (rotated, stained, struck through, blurred, JPEG) for robustness; the 28-invoice red team for
  attacks.
- **Holdout discipline**: since Friday afternoon the holdout is read once per final candidate, not per commit, and
  the report says how often. Earlier versions were scored on it more often, so we say Kaggle public is the honest
  number.
- **Every run is logged** in `eval/runs.csv`: commit, model, per-field scores, false pays, false refusals,
  predictions hash.
- **0 false pays**: the PR #42 final has 0 wrong decisions on dev 300 and holdout 100 (dev 0.998, holdout 0.995)
  **[measured]**. On damaged copies, current `main` gives 13 false refusals and **0 false pays** (PR #59, answers
  from a local cache) **[measured]**; the report's older run had 16 to 1. The pipeline refuses what it cannot
  read; it does not pay it.
- With the true fields, `decide.py` decides all 300 dev and 100 holdout invoices right: every remaining error is
  a reading error.
- Kaggle public: 0.796 → 0.890 → 0.947 → **0.960** (TODO: final). Test is harder: more invoices without QR, and 40% of
  test invoices come from suppliers that appear in no train invoice.
- One negative result to name: `check_labels` looked fine on dev and cost 0.018 on Kaggle (0.918 vs 0.936), so we
  dropped it. Lesson: compare how often a rule fires on test with dev.

## 4. Apertus at the core, sovereignty, open weights

- **Rule 6a(i)**: Apertus v1.5 extracts every field. OCR text, the QR payload and the database only check,
  correct and combine; a field Apertus left empty stays empty (`decide.corrected`). The decision is built on
  those Apertus fields.
- **Model**: `apertus-v1-5-70b` for every question, `apertus-v1-5-8b` as fallback when the 70B's answer is
  broken JSON. Measured A/B on the same pipeline: 70B + 8B fallback dev 0.971 / holdout 0.977 vs 8B alone
  0.960 / 0.971. Temperature 0, pinned ids, every answer cached by content hash, so the sponsor can re-run us
  (rule 7d).
- **Sovereignty**: Apertus is open, Swiss and runs on premise or air-gapped. Supplier bank details need not leave
  the company, or at least Switzerland. No closed API anywhere at runtime (searched the code for OpenAI,
  Anthropic, Google, Azure, AWS, Mistral: 0 hits).
- **Open helpers, all Apache-2.0 or BSD, CPU only**: RapidOCR with PP-OCR models (OCR), zxing-cpp (QR),
  pypdfium2 (rendering), SQLite (company records). All 47 runtime packages OSI-licensed.

## Live demo ideas

- **A random receipt.** Pull a receipt out of a pocket, take a photo of it and upload it to the site, to show that
  Panky also works with invoices it has never seen.
  - Expect "Don't pay": the shop is not in Elsinore's records. The point to make is that Panky reads the receipt
    and says why it is refused.
  - The site takes PDF, JPG and PNG. An iPhone photo copied to the laptop may be HEIC, which it does not take.

## Likely jury questions (one-line answers)

- *Is it Apertus or regex?* Apertus extracts every field; regex, QR and the database only check.
- *Why not let Apertus decide?* An auditor needs "IBAN differs from file", not a model's feeling, and code
  cannot be talked into paying.
- *What do you still get wrong?* Dates and subtotals on blurry photos. When unsure, Panky refuses with a reason
  rather than pays. Next step: a HOLD queue for a human.
- *How fast?* About 15 s for one document; about 1,460 per hour measured with 8 in parallel.

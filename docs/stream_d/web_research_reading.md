# Web research: ideas to reduce reading errors (Fri 4 Dec, evening)

Owner: Batu (Stream D). For: Orhun (`ocr.py`, `qr.py`, `extract.py`), Julien (eval, final picks).
Question: which techniques from the web would cut OCR and extraction errors on **unseen** invoices (private set),
not only on dev? Sources: arXiv, PaddleOCR and RapidOCR docs, OpenCV docs, benchmarks, practitioner write-ups.
Kaggle discussion for `hackapertus-artificialy` had no topics when checked. Reddit could not be opened from the
browser used for this research, so it is not covered.

Filters used: Apertus is the only LLM; OCR and QR helpers must be open weights; no tuning on test or holdout
(rule 6c(iii)); everything reproducible from the commit (rule 7d); copy values as printed, typos included.

## Bottom line

- **The cheapest real gain is a better OCR model, not a better prompt.** We run RapidOCR's default
  (PP-OCRv6 *small*, in `rapidocr>=3.9`). PP-OCRv6 *medium* is one config line away. Its vendor benchmark shows
  +1.9 pt recognition and +2.1 pt detection over small, plus about 200 extra diacritic characters (`Sàrl`, `l'`).
  It is general, applies to every scanned invoice, and doesn't depend on dev cases.
- **Second: a "two readings disagree → re-read" gate** (Hunter/Mapper, arXiv 2606.24420). It targets our
  worst decision error, Apertus filling in a field that isn't printed, and it uses Apertus only.
- **Don't spend time on logprob confidence, VLM-OCR or LLM post-correction of OCR text.** The sources say
  they don't separate right from wrong readings, or they "correct" typos we must keep.
- The final picks in B9 stand (#42 and `final_test_526d15f.csv`). Treat these ideas as post-freeze candidates: run
  one only if there is time for a dev score (`make score`) and one holdout check before 14:30, and drop any that
  doesn't help on dev.

## Ranked shortlist

| # | Idea | Source | Our error types it hits | Effort | Rule risk | Generalises to private? |
|---|---|---|---|---|---|---|
| 1 | **Switch RapidOCR to PP-OCRv6 medium** (`Det.model_type` / `Rec.model_type` = `ModelType.MEDIUM`) | [PP-OCRv6 docs](https://www.paddleocr.ai/latest/en/version3.x/algorithm/PP-OCRv6/PP-OCRv6.html), [RapidOCR usage](https://rapidai.github.io/RapidOCRDocs/main/install_usage/rapidocr/usage/) | OCR misreads (B7 cause E: `I'Industrie`, `Sârl`), scrambled header lines (A, H), blurry scans and photos | 1 h + one full OCR re-run (cache key `READER` must change). CPU about 2.5x slower per page (ONNX on Xeon: 3.3 s vs 0.6 s per image) | None. Apache-2.0, open weights, OCR only transcribes | **High.** Model-level, no dev-specific constant |
| 2 | **Two structurally different Apertus readings; re-read only where they disagree** (field-by-field "fill the schema" call vs a "list every labelled value you see" call) | [ExtractConf, arXiv 2606.24420](https://arxiv.org/abs/2606.24420) | Apertus fills a field that isn't printed (B7 G → false pay), Apertus leaves a printed field empty (C), wrong value picked (B) | Half a day. About 2x LLM calls; cached, so rule 7d still holds | None. Both calls are Apertus; code only compares | **High.** The paper reports transfer to another document type without retraining (0.858 AUC on receipts) |
| 3 | **Test-time augmentation only on weak lines:** re-OCR a low-confidence line crop at 2x scale and with contrast or binarisation (CLAHE, Sauvola); keep the reading with the higher OCR score | [TTA for OCR, IbPRIA 2023 poster](https://www.dlsi.ua.es/~jgallego/projects/DOReMI/assets/ibpria23_tta_poster.pdf), [multiscale Sauvola](https://www.lrde.epita.fr/wiki/Publications/lazzara.13.ijdar) | Letter-spaced capitals (A), faint B/W scans, photos | 2–3 h. It extends what `better_lines` already does (two readings, `MARGIN`) | None | Medium–high. One general threshold. Gains only where OCR is unsure |
| 4 | **Detector settings for letter-spaced headers:** higher `Det.unclip_ratio` / `use_dilation` so spaced letters merge into one box, or `return_word_box=True` and re-join tokens by gap | [RapidOCR config](https://rapidai.github.io/RapidOCRDocs/main/install_usage/rapidocr/usage/) | B7 A (`DATA EMISSIONE` → `DA 2 D0 RA`): 11 fields on 6 dev invoices | 1–2 h. Run it only on lines that are mostly 1–3 character tokens | None | Medium. The fix is general, but the header style comes from one template |
| 5 | **WeChat QR detector as a fallback when zxing finds no QR** (CNN detector + super-resolution, made for damaged and small codes) | [OpenCV wechat_qrcode](https://docs.opencv.org/4.x/d5/d04/classcv_1_1wechat__qrcode_1_1WeChatQRCode.html), [LearnOpenCV](https://learnopencv.com/wechat-qr-code-scanner-in-opencv), [QR reader benchmark](https://www.dynamsoft.com/codepool/qr-code-reading-benchmark-and-comparison.html) | IBAN / reference / amount cross-check missing on photos and tilted scans. QR is our strongest check of the fields with weight 3 | 2 h. Needs `opencv-contrib-python-headless` in place of `opencv-python-headless` (both provide `cv2`; only one may be installed). Models are Apache-2.0 | Low. QR stays a check (rule 6a); parse only `SPC/0200/1` as today | **First measure the headroom:** count train invoices with a visible QR block but no zxing decode. If that count is near 0, skip it |
| 6 | **Straighten before OCR:** median-slope deskew of line boxes (already proposed in B8); for photos, document unwarping (UVDoc, also PaddleOCR's `use_doc_unwarping`) | [UVDoc, arXiv 2302.02887](https://arxiv.org/abs/2302.02887), [code](https://github.com/tanguymagne/UVDoc) | Tilted pages mixing lines (7 of the 11 remaining dev fields per B8), dates taken from the wrong column (B) | Deskew 1–2 h. Unwarp half a day; check the model licence before use | None (helper model, transcription only) | High for deskew. Unwarp helps only on photos and can hurt flat scans, so gate it on detected skew or warp |
| 7 | **Native image next to OCR text for the hard fields** (Apertus 1.5 is multimodal; `extract.page_images` exists) | [arXiv 2509.04469](https://arxiv.org/abs/2509.04469) (image input beat a text-parse path on scanned invoices), [Apertus 1.5 paper](https://arxiv.org/abs/2610.15542) | Every OCR misread; most useful as the re-read in idea 2 or 3 | Already wired; needs a measured dev run | None (Apertus) | Medium. Apertus vision on small text is untested in our data. Use it as a tie-breaker only, never alone |

## What not to do (and why)

| Idea | Why not |
|---|---|
| Token logprobs or "how sure are you" as a confidence gate | ExtractConf (2606.24420) reports that logprobs, stated confidence and multi-sample self-consistency all collapse toward "confident" at practical thresholds. Disagreement between two different readings separates right from wrong much better (idea 2) |
| LLM rewrite of the OCR text before extraction | [arXiv 2502.01205](https://arxiv.org/abs/2502.01205) ("no free lunches"): LLM post-correction often adds errors. It also "fixes" typos, and we must copy them as printed (`Urdofr`) |
| VLM-OCR (Qwen-VL, olmOCR, etc.) in place of PP-OCR | PP-OCRv6 docs show VLMs replacing printed text with what the language model expects (hallucinated corrections), and they score below PP-OCRv6 medium on the vendor's recognition benchmark. Licence and jury risk too: Apertus must do the extraction |
| Majority vote across test invoices of the same vendor (transductive) | It uses test inputs to change other test answers. That is not label probing, but it sits close to rule 6c and would overwrite deliberately tampered fields. Not worth the risk |
| Fine-tuning Apertus on train now | Allowed in principle ("our fine-tunes"), but there isn't enough time to train, evaluate and keep it reproducible before Saturday 14:30 |

## How to test, in order (dev only, holdout once at the end)

1. Idea 1: re-OCR dev with `MEDIUM`, then `make score`. Compare field errors by cause with
   `eval/dev_errors_8a03719_70b.txt`. Keep it only if extraction rises and no decision flips the wrong way.
2. Idea 5, headroom count only: train invoices with a QR block but no zxing decode. Build it only if the count is above 0.
3. Idea 2 on top of the winner of step 1. Report the number of re-reads triggered and the fields flipped either way.
4. One holdout run of the final combination. If it drops, revert.

Numbers above are from the sources, not from our data. Nothing in this file has been measured on our pipeline yet.

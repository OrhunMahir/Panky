# /// script
# dependencies = ["vllm==0.34.0", "pypdfium2", "huggingface_hub"]
# ///
"""The reading PANKY_READER=q: every page transcribed by an open-weights vision model.

A supporting model for the reading, as the OCR is (rule B6(a)(iii)): Qwen/Qwen3-VL-32B-Instruct (Apache-2.0,
weights public, 33.4B parameters) turns the image of a page into plain text. It extracts no field and takes
no decision: Apertus reads its text exactly as it reads the OCR text (panky.extract), and panky.vision_codes
combines the two readings.

    uv run src/panky/vlm_transcribe_job.py transcribe data out/transcriptions.jsonl   # GPU with 80 GB or more
    uv run python src/panky/vlm_transcribe_job.py load out/transcriptions.jsonl data  # writes cache/ocr

'transcribe' reads every PDF in the subfolders of the first argument (data/test, data/train ...). The
committed transcriptions of the 416 test pages (cache/ocr, key name:size:page:q, field "model") were made
this way on 5 Dec 2026 on one Nvidia H200 (Hugging Face Jobs, 1225 pages in 11.5 minutes) with vLLM 0.34.0,
bfloat16, greedy decoding, and the model at REVISION, the head of its repository on that day. A rerun on
other hardware may differ in single characters (GPU arithmetic); the committed cache is what the submission
was built from, and `make reproduce-c10` rebuilds it without any model.
"""

import base64
import hashlib
import io
import json
import sys
import time
from pathlib import Path

MODEL = "Qwen/Qwen3-VL-32B-Instruct"
REVISION = "0cfaf48183f594c314753d30a4c4974bc75f3ccb"
LONG_SIDE = 1800  # pixels of the longer side of the page image
PROMPT = (
    "Transcribe all text on this invoice page exactly as printed, in reading order. Keep the layout: each table "
    "row on one line with its cells separated by two spaces, and a label on the same line as its value "
    "(e.g. 'Total  CHF 1'234.50'). Copy every character as printed, including typos, accents, punctuation, "
    "spacing inside numbers and number formats. Do not translate, correct, complete, summarize or add anything. "
    "If a spot is covered, blacked out or unreadable, write nothing for it; never guess a value."
)


def transcribe(folder: Path, out: Path) -> None:
    import pypdfium2 as pdfium
    from vllm import LLM, SamplingParams

    pages, conversations = [], []
    for pdf in sorted(folder.glob("*/*.pdf")):
        document = pdfium.PdfDocument(pdf)
        for index in range(len(document)):
            width, height = document[index].get_size()
            image = document[index].render(scale=LONG_SIDE / max(width, height)).to_pil().convert("RGB")
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
            pages.append({"split": pdf.parent.name, "name": pdf.name, "size": pdf.stat().st_size, "page": index})
            conversations.append(
                [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}},
                                              {"type": "text", "text": PROMPT}]}]
            )
    print(len(pages), "pages", flush=True)
    llm = LLM(model=MODEL, revision=REVISION, max_model_len=10240, limit_mm_per_prompt={"image": 1}, seed=0,
              gpu_memory_utilization=0.92)
    started = time.time()
    outputs = llm.chat(conversations, SamplingParams(temperature=0.0, max_tokens=1500, seed=0))
    print(f"done in {time.time() - started:.0f}s", flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as file:
        for page, output in zip(pages, outputs, strict=True):
            file.write(json.dumps({**page, "text": output.outputs[0].text, "model": MODEL}) + "\n")


def trimmed(text: str) -> str:
    """A transcription that ends in a loop (the same block of 1-8 lines again and again until the token cap)
    keeps one copy of the block; the lines before it are kept as read. No page of the 32B run needed it."""
    for lines in (text.splitlines(), text.splitlines()[:-1]):  # the last line may be cut off at the token cap
        for size in range(1, 9):
            block, copies = lines[-size:], 1
            while len(lines) >= size * (copies + 1) and lines[-size * (copies + 1): -size * copies] == block:
                copies += 1
            if copies >= 3:
                return "\n".join(lines[: len(lines) - size * (copies - 1)])
    return text


def load(results: Path, data: Path, cache: Path = Path("cache/ocr")) -> None:
    """Write the transcriptions where ocr.read_page looks for them (READER q), for the PDFs present in data."""
    cache.mkdir(parents=True, exist_ok=True)
    written = cut = 0
    for line in results.open(encoding="utf-8"):
        row = json.loads(line)
        pdf = data / row["split"] / row["name"]
        if not pdf.exists():
            continue
        if pdf.stat().st_size != row["size"]:
            raise SystemExit(f"{pdf} is not the file that was transcribed")
        key = hashlib.sha256(f"{row['name']}:{row['size']}:{row['page']}:q".encode()).hexdigest()
        text = trimmed(row["text"])
        cut += text != row["text"]
        record = {"text": text, "model": row["model"], "trimmed": text != row["text"]}
        (cache / f"{key}.json").write_text(json.dumps(record))
        written += 1
    print(written, "pages written,", cut, "loops trimmed")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "transcribe":
        transcribe(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 4 and sys.argv[1] == "load":
        load(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        sys.exit(__doc__)

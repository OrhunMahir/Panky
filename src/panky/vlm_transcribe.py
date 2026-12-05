"""Third reader: an open-weight vision model (Qwen3-VL-4B, Apache-2.0) transcribes each page; Apertus still
extracts every field from that text (rule 6a(i)). Writes cache/ocr/<sha256(name:size:page:q)>.json like ocr.py.
    vlm/bin/python transcribe.py <cache_dir> <pdf> [<pdf> ...]"""
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import pypdfium2 as pdfium
from mlx_vlm import generate, load
from mlx_vlm.prompt_utils import apply_chat_template

MODEL = "mlx-community/Qwen3-VL-4B-Instruct-4bit"
LONG_SIDE = 1600  # pixels; more is slower and did not read better on the probe pages
PROMPT = ("Transcribe all text on this invoice page exactly as printed, line by line in reading order. "
          "Put the cells of one table row on one line, separated by two spaces. Keep typos, accents, "
          "punctuation and number formats as printed. Do not translate, correct, summarize or add anything.")

def key(pdf: Path, index: int) -> str:
    return hashlib.sha256(f"{pdf.name}:{pdf.stat().st_size}:{index}:q".encode()).hexdigest()

def main() -> None:
    cache = Path(sys.argv[1]); cache.mkdir(parents=True, exist_ok=True)
    model, processor = load(MODEL)
    prompt = apply_chat_template(processor, model.config, PROMPT, num_images=1)
    for arg in sys.argv[2:]:
        pdf = Path(arg); doc = pdfium.PdfDocument(pdf)
        for index in range(len(doc)):
            out = cache / f"{key(pdf, index)}.json"
            if out.exists():
                continue
            page = doc[index]; w, h = page.get_size()
            image = page.render(scale=LONG_SIDE / max(w, h)).to_pil().convert("RGB")
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                image.save(f.name)
            t = time.time()
            result = generate(model, processor, prompt, image=[f.name], max_tokens=2000, temperature=0.0, verbose=False)
            os.unlink(f.name)
            text = getattr(result, "text", result)
            partial = out.with_suffix(f".{os.getpid()}.tmp")
            partial.write_text(json.dumps({"text": text, "model": MODEL}))
            partial.replace(out)
            print(f"{pdf.stem} p{index + 1} {time.time() - t:.0f}s {len(text)} chars", flush=True)

if __name__ == "__main__":
    main()

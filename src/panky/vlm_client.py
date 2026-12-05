"""The vision transcription of a page, asked from a model server at run time.

The committed transcriptions were made in one batch (panky.vlm_transcribe_job). A deployment serves the same
open-weights model behind an OpenAI-compatible endpoint, for example

    vllm serve Qwen/Qwen3-VL-32B-Instruct --revision 0cfaf48183f594c314753d30a4c4974bc75f3ccb

and sets VLM_BASE_URL (and VLM_NAME, VLM_API_KEY if needed). `transcribe` sends each page that has no
transcription yet with the prompt, image size and decoding of the batch job, and writes the answer where
ocr.read_page looks for it (READER q). The model only transcribes; Apertus reads its text (rule B6(a)(i)).
Without VLM_BASE_URL nothing is sent and pages without a transcription stay without one.
"""

import base64
import hashlib
import io
import json
import os
from pathlib import Path

import httpx
import pypdfium2 as pdfium

from . import ocr
from .vlm_transcribe_job import LONG_SIDE, MODEL, PROMPT, trimmed


def cached(pdf: Path, index: int) -> Path:
    name = f"{pdf.name}:{pdf.stat().st_size}:{index}:q"
    return ocr.CACHE / f"{hashlib.sha256(name.encode()).hexdigest()}.json"


def available(pdf: Path) -> bool:
    """Whether every page of the invoice has a transcription, or a server is set that can make one."""
    if os.environ.get("VLM_BASE_URL"):
        return True
    return all(cached(pdf, index).exists() for index in range(ocr.page_count(pdf)))


def page_png(pdf: Path, index: int) -> bytes:
    page = pdfium.PdfDocument(pdf)[index]
    width, height = page.get_size()
    image = page.render(scale=LONG_SIDE / max(width, height)).to_pil().convert("RGB")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def transcribe(pdf: Path, timeout: float = 300) -> int:
    """Ask the server for every page of the invoice that has no transcription; the number of pages asked."""
    base = os.environ.get("VLM_BASE_URL")
    if not base:
        return 0
    model = os.environ.get("VLM_NAME", MODEL)
    headers = {"Authorization": f"Bearer {os.environ['VLM_API_KEY']}"} if os.environ.get("VLM_API_KEY") else {}
    asked = 0
    for index in range(ocr.page_count(pdf)):
        out = cached(pdf, index)
        if out.exists():
            continue
        url = "data:image/png;base64," + base64.b64encode(page_png(pdf, index)).decode()
        body = {
            "model": model,
            "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}},
                                                      {"type": "text", "text": PROMPT}]}],
            "temperature": 0,
            "max_tokens": 1500,
            "seed": 0,
        }
        response = httpx.post(base.rstrip("/") + "/chat/completions", json=body, headers=headers, timeout=timeout)
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"] or ""
        cut = trimmed(text)
        out.parent.mkdir(parents=True, exist_ok=True)
        partial = out.with_suffix(f".{os.getpid()}.tmp")
        partial.write_text(json.dumps({"text": cut, "model": model, "trimmed": cut != text}))
        partial.replace(out)
        asked += 1
    return asked

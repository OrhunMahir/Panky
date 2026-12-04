# /// script
# requires-python = ">=3.11"
# dependencies = ["vllm", "pypdfium2", "pillow", "huggingface_hub"]
# ///
"""PaddleOCR-VL-1.6 as a plain transcriber (prompt 'OCR:' only) over a private dataset of dev invoice PDFs, via vLLM.
Per page the rotation (0/90/180/270) with the highest mean log-probability on a short probe is chosen, then the page
is transcribed. Greedy decoding (temperature 0, seed 0), pinned model revision. Results go back to the dataset."""
import base64, io, json, os, sys, time
import pypdfium2 as pdfium
from huggingface_hub import snapshot_download, upload_file
from vllm import LLM, SamplingParams

REPO, REV = "PaddlePaddle/PaddleOCR-VL-1.6", "132c45f52c0a26ed5a6b2f6bd8e3985794cc27dd"
DATA = sys.argv[1]
local = snapshot_download(DATA, repo_type="dataset")
llm = LLM(model=REPO, revision=REV, trust_remote_code=True, max_model_len=8192, max_num_batched_tokens=16384,
          enable_prefix_caching=False, mm_processor_cache_gb=0, seed=0, limit_mm_per_prompt={"image": 1})

def conv(img):
    buf = io.BytesIO(); img.save(buf, "PNG")
    url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    return [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": "OCR:"}]}]

pages = []  # (key, page_no, PIL image)
for folder in ("degraded", "train"):
    for name in sorted(os.listdir(f"{local}/{folder}")):
        pdf = pdfium.PdfDocument(f"{local}/{folder}/{name}")
        for n in range(len(pdf)):
            pages.append((f"{folder}/{name[:-4]}", n, pdf[n].render(scale=2.0).to_pil().convert("RGB")))
print("pages", len(pages), flush=True)
t = time.time()
angles = (0, 90, 180, 270)
probe = SamplingParams(temperature=0, max_tokens=48, logprobs=0, seed=0)
outs = llm.chat([conv(img.rotate(a, expand=True)) for _, _, img in pages for a in angles], probe)
best, probes = [], []
for k in range(len(pages)):
    scores = {}
    for j, a in enumerate(angles):
        o = outs[4 * k + j].outputs[0]
        scores[a] = o.cumulative_logprob / max(len(o.token_ids), 1)
    best.append(max(scores, key=scores.get)); probes.append(scores)
print("probes done", round(time.time() - t), flush=True)
full = SamplingParams(temperature=0, max_tokens=4096, seed=0)
outs = llm.chat([conv(img.rotate(b, expand=True)) for (_, _, img), b in zip(pages, best)], full)
print("transcription done", round(time.time() - t), flush=True)
texts, log = {}, []
for (key, n, _), b, p, o in zip(pages, best, probes, outs):
    text = o.outputs[0].text
    texts.setdefault(key, []).append(f"[page {n + 1}]\n{text}")
    log.append({"doc": key, "page": n, "rotation": b, "probes": p, "tokens": len(o.outputs[0].token_ids),
                "finish": o.outputs[0].finish_reason})
results = {k: "\n\n".join(v) for k, v in texts.items()}
for fn, obj in (("vl_text.json", results), ("vl_log.json", {"model": REPO, "revision": REV, "pages": log})):
    json.dump(obj, open(f"/tmp/{fn}", "w"), ensure_ascii=False)
    upload_file(path_or_fileobj=f"/tmp/{fn}", path_in_repo=f"results/{fn}", repo_id=DATA, repo_type="dataset")
print("done", len(results), round(time.time() - t), flush=True)

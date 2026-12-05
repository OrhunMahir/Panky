"""Apertus through an OpenAI-compatible endpoint, with a disk cache so a rerun gives the same answers.

Settings come only from the environment (or a `.env` file): LLM_NAME, LLM_BASE_URL, LLM_API_KEY.
"""

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

import httpx

CACHE_DIR = Path(os.environ.get("PANKY_CACHE", "cache/llm"))
LOG_FILE = Path("logs/llm_calls.jsonl")
_LAST = threading.local()  # the request key of this thread's last chat(), for unanswered()


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=VALUE lines into the environment; variables already set win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_dotenv()
# Without a .env, the committed non-secret settings still apply (model names, routing). They are part of
# the key of every cached answer: with them a fresh clone finds the committed answers and reproduces the
# final file; without them every invoice fails on a missing LLM_NAME. A .env and the environment win.
load_dotenv(Path(".env.example"))


def chat(messages: list[dict], model: str | None = None, schema: dict | None = None,
         max_tokens: int = 1200, retries: int = 3) -> str:
    """One chat completion at temperature 0. Cached on disk by the full request."""
    body: dict = {
        "model": model or os.environ["LLM_NAME"],
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if schema is not None:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": schema, "strict": True},
        }
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    cached = CACHE_DIR / key[:2] / f"{key}.json"
    _LAST.request = key
    if cached.exists():
        return json.loads(cached.read_text())["content"]
    if os.environ.get("PANKY_CACHE_ONLY") == "1":
        # Treat a missing strong answer like a failed request, never as an 8B fallback.
        raise httpx.RequestError(f"missing Apertus cache entry {key}")

    url = os.environ["LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {os.environ['LLM_API_KEY']}"}
    for attempt in range(retries):
        start = time.time()
        try:
            response = httpx.post(url, headers=headers, json=body, timeout=180)
            response.raise_for_status()
            # a body that is no JSON (a proxy's error page) is a failure of the server, not an answer of Apertus
            try:
                data = response.json()
            except ValueError as error:
                raise httpx.DecodingError(f"the server's reply is no JSON: {error}", request=response.request) from error
            break
        except (httpx.HTTPError, httpx.TimeoutException):
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    content = data["choices"][0]["message"]["content"] or ""
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"model": body["model"], "content": content}))
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as log:
        log.write(json.dumps({"model": body["model"], "request": key, "seconds": round(time.time() - start, 2),
                              "usage": data.get("usage"),
                              "budget_remaining": response.headers.get("x-keera-budget-remaining")}) + "\n")
    return content


def unanswered(where: str) -> None:
    """Say loudly that Apertus' last answer in this thread was no JSON and is read as "no answer".

    The reading is not changed (the committed answers must still give the same file, rule 7d); the warning
    names the cached answer, so a run shows how often a question went unanswered instead of hiding it.
    """
    print(f"WARNING unanswered: Apertus' answer to {where} is no JSON and counts as no answer "
          f"(request {getattr(_LAST, 'request', '?')[:12]})", file=sys.stderr)

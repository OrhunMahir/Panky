"""The site: what is paid and what is not, and each invoice with what is wrong highlighted on it.

    uv run --group demo python app/web.py      then open http://localhost:8000

It shows saved results (logs/*_detail.jsonl, or the recorded invoices), so it needs no API key.
"""

import io
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import results
import tricks
import uvicorn
from boxes import page_boxes
from PIL import Image
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from panky import ocr

HERE = results.ROOT / "app"
templates = Jinja2Templates(HERE / "templates")
templates.env.filters |= {
    "money": results.money,
    "short": results.short_money,
    "day": results.long_date,
    "iban": results.iban_groups,
    "tags": results.tags,
}
RESULTS = results.load_results()
WAITING: dict[str, tuple[dict, str]] = {}  # tampered invoices: what they were made from, and how
TITLES = {"stopped": "Invoices not paid", "ready": "Invoices ready to pay", "all": "All invoices"}


def amount(result: dict) -> float:
    return result.get("extraction", {}).get("total") or 0.0


def invoices(show: str, why: str = "", find: str = "") -> list[dict]:
    """The invoices with one decision, or all of them, largest amount first. Attack tests are left out."""
    chosen = [r for r in RESULTS.values() if not r["id"].startswith("rt-")]
    if show != "all":
        wanted = "pay" if show == "ready" else "not_pay"
        chosen = [r for r in chosen if r["disposition"] == wanted]
    if why:
        chosen = [r for r in chosen if why in results.tags(r["reasons"])]
    if find:
        chosen = [r for r in chosen if find.lower() in search_text(r)]
    return sorted(chosen, key=amount, reverse=True)


def search_text(result: dict) -> str:
    x = result.get("extraction")
    return f"{result['id']} {x['issuer']['name']} {x['number']}".lower() if x else result["id"]


def sums(chosen: list[dict]) -> str:
    totals: Counter = Counter()
    for result in chosen:
        if amount(result):
            totals[result["extraction"]["currency"] or "?"] += amount(result)
    return " and ".join(
        f"{currency} {results.money(total, 0)}" for currency, total in sorted(totals.items())
    )


def stopped_by_reason(stopped: list[dict]) -> list[dict]:
    """For each reason, the invoices it stopped and their amounts, the largest first."""
    by_tag = defaultdict(list)
    for result in stopped:
        for tag in results.tags(result["reasons"]):
            by_tag[tag].append(result)
    rows = [
        {
            "tag": tag,
            "count": len(chosen),
            "sums": sums(chosen),
            "francs": sum(
                results.in_francs(amount(r), r["extraction"]["currency"])
                for r in chosen
                if amount(r)
            ),
        }
        for tag, chosen in by_tag.items()
    ]
    return sorted(rows, key=lambda row: row["francs"], reverse=True)


def home(request: Request) -> Response:
    stopped, ready = invoices("stopped"), invoices("ready")
    context = {
        "stopped": len(stopped),
        "stopped_sum": sums(stopped),
        "reasons": stopped_by_reason(stopped),
        "rate": results.EUR_IN_CHF,
        "ready": len(ready),
        "ready_sum": sums(ready),
        "largest": ready[:8],
    }
    return templates.TemplateResponse(request, "home.html", context)


def review(request: Request) -> Response:
    """The list of one half of the invoices, or of a search, next to the selected invoice."""
    show = request.query_params.get("show", "")
    show = show if show in TITLES else "all"
    why = request.query_params.get("why", "")
    find = request.query_params.get("find", "").strip()
    context = {
        "show": show,
        "why": why,
        "find": find,
        "title": TITLES[show],
        "reasons": Counter(
            t for r in invoices(show) for t in results.tags(r["reasons"])
        ).most_common(),
        "invoices": invoices(show, why, find),
    }
    return templates.TemplateResponse(request, "review.html", context)


def get_result(request: Request) -> dict:
    """Only ids we have results for are served, so an id never reaches the disk unchecked."""
    result = RESULTS.get(request.path_params["id"])
    if result is None:
        raise HTTPException(404)
    return result


def invoice(request: Request) -> Response:
    result = get_result(request)
    show = "ready" if result["disposition"] == "pay" else "stopped"
    ids = [r["id"] for r in invoices(show)]
    place = ids.index(result["id"]) if result["id"] in ids else -1
    x = result.get("extraction")
    reasons = [
        {
            "text": text,
            "fields": " ".join(results.REASON_FIELDS.get(reason.split(":")[0], ())),
            "evidence": results.mark_wrong_digits(results.evidence(reason, x), x) if x else [],
        }
        for reason, text in results.explanations(result["reasons"])
    ]
    return templates.TemplateResponse(
        request,
        "invoice.html",
        {
            "result": result,
            "pane": "pane" in request.query_params,  # next to the list, which has its own bar
            "x": x,
            "show": show,
            "reasons": reasons,
            "checks": results.check_rows(result["reasons"]),
            "pages": range(ocr.page_count(results.find_pdf(result["id"]))),
            "place": place + 1,
            "count": len(ids),
            "previous": ids[place - 1] if place > 0 else None,
            "next": ids[place + 1] if 0 <= place < len(ids) - 1 else None,
        },
    )


def trick_page(request: Request) -> Response:
    context = {
        "invoices": [RESULTS[i] for i in tricks.INVOICES if i in RESULTS],
        "tricks": tricks.TRICKS,
        "longest": tricks.MAX_TEXT,
    }
    return templates.TemplateResponse(request, "trick.html", context)


async def send_trick(request: Request) -> Response:
    """Tamper with a copy of the invoice. The answer is the id under which it can be looked at."""
    asked = await request.json()
    invoice, trick = RESULTS.get(asked["invoice"]), asked["trick"]
    if invoice is None or invoice["id"] not in tricks.INVOICES or trick not in tricks.TRICKS:
        raise HTTPException(400)
    try:
        name = await run_in_threadpool(tricks.tamper, invoice, trick, str(asked["text"]))
    except tricks.NotPossible:
        return JSONResponse(
            {"problem": "There is no room for that on this invoice. Try another one."}
        )
    WAITING[name] = (invoice, trick)
    return JSONResponse({"id": name})


def check_trick(request: Request) -> Response:
    """Let the pipeline decide on the tampered invoice; if it cannot, show the same trick saved."""
    name = request.path_params["id"]
    if name not in WAITING:
        raise HTTPException(404)
    invoice, trick = WAITING[name]
    try:
        with ThreadPoolExecutor(1) as pool:  # the highlights are found while Apertus reads
            highlights = pool.submit(read_pages, results.find_pdf(name))
            RESULTS[name] = tricks.check(name)
            highlights.result()
    except Exception as error:  # noqa: BLE001 - the AI server may be down; the demo goes on and says so
        print(f"Live check failed: {error!r}", file=sys.stderr)
        saved = tricks.SAVED[trick]
        if saved not in RESULTS:
            return JSONResponse({"problem": "The AI server did not answer. Please try again."})
        sentence = (
            "The AI server did not answer. This is the same kind of trick from our saved tests."
        )
        return JSONResponse({"id": saved, "outcome": sentence})
    return JSONResponse({"id": name, "outcome": tricks.outcome(trick, invoice, RESULTS[name])})


def waiting(request: Request) -> Response:
    """A tampered invoice that is still being checked: its page, and its first page as an image."""
    name = request.path_params["id"]
    if name not in WAITING:
        raise HTTPException(404)
    if request.url.path.endswith(".jpg"):
        return Response(page_jpeg(name, 0), media_type="image/jpeg")
    return templates.TemplateResponse(request, "waiting.html", {"id": name, "pane": True})


@lru_cache(maxsize=200)
def page_jpeg(invoice_id: str, page: int) -> bytes:
    buffer = io.BytesIO()
    image = ocr.render(results.find_pdf(invoice_id), page, 2.0)
    Image.fromarray(image).save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def page_image(request: Request) -> Response:
    result, page = get_result(request), request.path_params["page"]
    if page >= ocr.page_count(results.find_pdf(result["id"])):
        raise HTTPException(404)
    headers = {"Cache-Control": "max-age=3600"}
    return Response(page_jpeg(result["id"], page), media_type="image/jpeg", headers=headers)


def read_pages(pdf: Path) -> list[list[dict]]:
    return [page_boxes(pdf, page) for page in range(ocr.page_count(pdf))]


def invoice_marks(request: Request) -> Response:
    result = get_result(request)
    return JSONResponse(results.marks(result, read_pages(results.find_pdf(result["id"]))))


app = Starlette(
    routes=[
        Route("/", home),
        Route("/invoices", review),
        Route("/invoice/{id}", invoice),
        Route("/invoice/{id}/page/{page:int}.jpg", page_image),
        Route("/invoice/{id}/marks", invoice_marks),
        Route("/trick", trick_page),
        Route("/trick", send_trick, methods=["POST"]),
        Route("/trick/{id}/check", check_trick, methods=["POST"]),
        Route("/trick/{id}", waiting),
        Route("/trick/{id}/page.jpg", waiting),
        Mount("/static", StaticFiles(directory=HERE / "static")),
    ]
)

if __name__ == "__main__":
    if not RESULTS:
        sys.exit("No results yet. Run: uv run python -m panky.run --split train --limit 20")
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=8000, log_level="warning")

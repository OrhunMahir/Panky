"""The site: an inbox of decided invoices, and each invoice with what is wrong highlighted on it.

    uv run --group demo python app/web.py      then open http://localhost:8000

It shows saved results (logs/*_detail.jsonl, or the recorded invoices), so it needs no API key.
"""

import io
import os
import sys
from collections import Counter, defaultdict
from functools import lru_cache

import results
import uvicorn
from boxes import page_boxes
from PIL import Image
from starlette.applications import Starlette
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
TABS = {"all": "invoices", "stopped": "stopped", "ready": "ready to pay"}


def amount(result: dict) -> float:
    return result.get("extraction", {}).get("total") or 0.0


def invoices(show: str, why: str = "", find: str = "") -> list[dict]:
    """The invoices of one tab of the inbox, largest amount first. Attack tests are not in it."""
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


def inbox(request: Request) -> Response:
    show = request.query_params.get("show", "all")
    show = show if show in TABS else "all"
    why = "" if show == "ready" else request.query_params.get("why", "")
    find = request.query_params.get("find", "").strip()
    halves = {tab: invoices(tab) for tab in TABS}
    context = {
        "show": show,
        "why": why,
        "find": find,
        "tabs": [(tab, len(halves[tab]), name, sums(halves[tab])) for tab, name in TABS.items()],
        "reasons": [] if show == "ready" else stopped_by_reason(halves["stopped"]),
        "rate": results.EUR_IN_CHF,
        "invoices": invoices(show, why, find),
    }
    return templates.TemplateResponse(request, "inbox.html", context)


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
            "evidence": results.evidence(reason, x) if x else "",
        }
        for reason, text in results.explanations(result["reasons"])
    ]
    return templates.TemplateResponse(
        request,
        "invoice.html",
        {
            "result": result,
            "pane": "pane" in request.query_params,  # next to the inbox: only the decision on top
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


def invoice_marks(request: Request) -> Response:
    result = get_result(request)
    pdf = results.find_pdf(result["id"])
    pages = [page_boxes(pdf, page) for page in range(ocr.page_count(pdf))]
    return JSONResponse(results.marks(result, pages))


app = Starlette(
    routes=[
        Route("/", inbox),
        Route("/invoice/{id}", invoice),
        Route("/invoice/{id}/page/{page:int}.jpg", page_image),
        Route("/invoice/{id}/marks", invoice_marks),
        Mount("/static", StaticFiles(directory=HERE / "static")),
    ]
)

if __name__ == "__main__":
    if not RESULTS:
        sys.exit("No results yet. Run: uv run python -m panky.run --split train --limit 20")
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=8000, log_level="warning")

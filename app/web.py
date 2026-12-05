"""The site: what is paid and what is not, and each invoice with what is wrong highlighted on it.

    uv run --group demo python app/web.py      then open http://localhost:8000

It shows saved results (logs/*_detail.jsonl, or the recorded invoices), so it needs no API key.
"""

import io
import json
import os
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from datetime import date, datetime
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from uuid import uuid4

import arrivals
import ask
import drafts
import mistakes
import payments
import people
import repaint
import results
import translate
import tricks
import uvicorn
import words
from boxes import full_speed, page_boxes, start_reader
from PIL import Image
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import HTTPConnection, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates
from starlette.types import ASGIApp, Receive, Scope, Send
from words import t

from panky import ocr

HERE = results.ROOT / "app"
templates = Jinja2Templates(HERE / "templates")
templates.env.filters |= {
    "money": results.money,
    "short": results.short_money,
    "short_whole": lambda amount: results.money(amount, 0),
    "day": results.long_date,
    "iban": results.iban_groups,
    "tags": results.tags,
}
templates.env.globals |= {"t": t, "languages": words.LANGUAGES, "language": words.current.get}
templates.env.globals |= {"names": people.NAMES, "roles": people.ROLES, "role": people.current.get}
templates.env.globals["seen"] = lambda: len(people.HISTORY)
# In the address of every page image, so that browsers do not show one from before a restart.
templates.env.globals["started"] = int(datetime.now().timestamp())
templates.env.tests["paid"] = lambda result: is_paid(result)
RESULTS = results.load_results()
ARTISTS = ThreadPoolExecutor(3)  # they draw the translated pages
DRAWN = results.ROOT / "cache" / "pages"  # the pages that were drawn already
# What decides how a translated page looks: when it changes, the pages are drawn again.
ARTISTS_RULES = [
    sha256(file.read_bytes()).hexdigest()
    for file in (HERE / "repaint.py", HERE / "translate.py", translate.FILE)
]
READERS = ThreadPoolExecutor(6)  # they see to the new invoices
PAGES: dict[
    str, ProcessPoolExecutor
] = {}  # the processes that read their pages, while the site goes on
ARRIVING = Lock()
NEW: dict = {"batch": "", "files": {}}  # the invoices that were dropped last, by id
WAITING: dict[str, tuple[dict, str]] = {}  # tampered invoices: what they were made from, and how
TITLES = {
    "stopped": "Invoices not paid",
    "unsure": "Not sure, please check",
    "ready": "Invoices ready to pay",
    "asked": "Questions to the accountant",
    "done": "Checked invoices",
    "sent": "Invoices in a bank file",
    "all": "All invoices",
}
# What people decided, by invoice id. It overrules the pipeline; delete the file to start over.
# "ask" is a question to the accountant: the invoice is not paid until it is answered.
DECISIONS_FILE = results.ROOT / "logs" / "decisions.json"
DECISIONS: dict[str, dict] = (
    json.loads(DECISIONS_FILE.read_text(encoding="utf-8")) if DECISIONS_FILE.exists() else {}
)
SENT = payments.in_a_file()  # the invoices that are in a bank file


def is_paid(result: dict) -> bool:
    return DECISIONS.get(result["id"], result)["disposition"] == "pay"


def pile(result: dict) -> str:
    """Where the invoice waits; nobody has to go over those that were decided on ("done")."""
    if result["id"] in SENT:
        return "sent"
    if is_paid(result):
        return "ready"
    if result["id"] in DECISIONS:
        return "asked" if DECISIONS[result["id"]]["disposition"] == "ask" else "done"
    return "unsure" if results.is_unsure(result["reasons"]) else "stopped"


def amount(result: dict) -> float:
    return result.get("extraction", {}).get("total") or 0.0


def invoices(show: str, why: str = "", find: str = "") -> list[dict]:
    """One pile of invoices, or all of them: what was just dropped, then the largest amounts. Attack tests are left out."""
    chosen = [r for r in list(RESULTS.values()) if not r["id"].startswith("rt-")]
    if show == "done":
        chosen = [r for r in chosen if r["id"] in DECISIONS and pile(r) != "asked"]
    elif show != "all":
        chosen = [r for r in chosen if pile(r) == show]
    if why:
        chosen = [r for r in chosen if why in results.tags(r["reasons"])]
    if find:
        chosen = [r for r in chosen if find.lower() in search_text(r) or find == r["id"]]
    return sorted(chosen, key=lambda r: (r.get("arrived", 0), amount(r)), reverse=True)


def search_text(result: dict) -> str:
    x = result.get("extraction")
    return f"{x['issuer']['name'] or ''} {x['number'] or ''}".lower() if x else ""


def sums(chosen: list[dict]) -> str:
    totals: Counter = Counter()
    for result in chosen:
        if amount(result) and result["extraction"]["currency"]:
            totals[result["extraction"]["currency"]] += amount(result)
    return f" {t('and')} ".join(
        f"{currency} {results.money(total, 0)}" for currency, total in sorted(totals.items())
    )


def piles() -> list[dict]:
    """The three parts of the bar: what is ready to pay, what to check and what is not paid."""
    names = {"ready": t("Ready to pay"), "unsure": t("To check"), "stopped": t("Not paid")}
    chosen = {show: invoices(show) for show in names}
    return [
        {"show": show, "name": names[show], "count": len(found), "sums": sums(found)}
        for show, found in chosen.items()
    ]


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


def time_saved(paid: list[dict]) -> dict | None:
    """Only for invoices that nobody had to decide on, as in docs/BUSINESS_VALUE.md: 9 minutes by hand,
    2 for a quick look here, at CHF 60 an hour."""
    minutes = (9 - 2) * sum(r["id"] not in DECISIONS for r in paid)
    return {"hours": round(minutes / 60), "francs": minutes} if minutes >= 60 else None


def home(request: Request) -> Response:
    context = {
        "sent": len(invoices("sent")),
        "reasons": stopped_by_reason(invoices("stopped")),
        "rate": results.EUR_IN_CHF,
        "done": len(invoices("done")),
        "asked": len(invoices("asked")),
        "to_approve": sum(not file.get("approved") for file in payments.made()),
        "saved": time_saved(invoices("ready") + invoices("sent")),
        "new": [row for row in reversed(new_rows()) if row["state"] != "waiting"],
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
    decided, pay = DECISIONS.get(result["id"]), is_paid(result)
    waits = pile(result)
    show = "done" if decided and waits not in ("sent", "asked") else waits
    open_to_all = not result["id"].startswith("rt-") and waits != "sent"
    pages = read_pages(results.find_pdf(result["id"]))
    original = translate.invoice_language(pages)
    mine = words.current.get()
    translated = mine if f"{original}-{mine}" in translate.translations() else ""
    # Drawn from now on, also when the browser only asks for the next invoice early.
    drawn = [drawing(result["id"], page, mine) for page in range(len(pages)) if translated]
    late = bool(wait(drawn, timeout=1).not_done)  # shown as printed until it is ready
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
            "pay": pay,
            "said": [said for said in ((decided or {}).get("question"), decided) if said],
            "buttons": decision_buttons(result) if open_to_all else [],
            "title": TITLES[show],
            "unsure": waits == "unsure",
            "original": t(words.NAMES.get(original, "")),
            "translated": translated,
            "late": late,
            "emails": drafts.emails(result, original) if x and open_to_all and not pay else [],
            "reasons": reasons,
            "checks": results.check_rows(result["reasons"]),
            "pages": range(len(pages)),
            "place": place + 1,
            "count": len(ids),
            "previous": ids[place - 1] if place > 0 else None,
            "next": ids[place + 1] if 0 <= place < len(ids) - 1 else None,
        },
    )


def decision_buttons(result: dict) -> list[dict]:
    """What the current person may decide. Whoever overrules the pipeline has to say why."""
    refused = result["disposition"] != "pay"
    labels = {
        "": t("Undo"),
        "not_pay": t("Keep unpaid") if refused else t("Don’t pay"),
        "pay": t("Pay anyway") if refused else t("Pay"),
        "ask": t("Ask the accountant"),
    }
    questions = {"ask": t("Your question"), "pay" if refused else "not_pay": t("Why?")}
    allowed = people.choices(people.current.get(), result, DECISIONS.get(result["id"]))
    main = (
        "ask" if "ask" in allowed and pile(result) == "unsure" else "not_pay" if refused else "pay"
    )
    return [
        {"value": c, "label": labels[c], "question": questions.get(c), "main": c == main}
        for c in allowed
    ]


async def asked_here(request: Request) -> dict:
    if request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
        raise HTTPException(403)  # another website must not decide in a person's name
    return await request.json()


async def decide(request: Request) -> Response:
    """People have the last word: pay, do not pay, ask the accountant, or leave it to the pipeline."""
    result, asked = get_result(request), await asked_here(request)
    invoice, choice = result["id"], asked["disposition"]
    before, role = DECISIONS.get(invoice), people.current.get()
    if invoice in SENT or choice not in people.choices(role, result, before):
        raise HTTPException(409)  # it is in a bank file, or someone else decided in the meantime
    note = str(asked.get("note", "")).strip()[:500]
    question = before and (before if before["disposition"] == "ask" else before.get("question"))
    if choice:
        now = datetime.now().isoformat(timespec="seconds")
        DECISIONS[invoice] = {"disposition": choice, "note": note, "at": now, "by": role}
        if question:
            DECISIONS[invoice]["question"] = question
    elif question and question is not before:
        DECISIONS[invoice] = question  # the question is open again
    else:
        DECISIONS.pop(invoice, None)
    DECISIONS_FILE.parent.mkdir(exist_ok=True)
    DECISIONS_FILE.write_text(json.dumps(DECISIONS, ensure_ascii=False, indent=1), encoding="utf-8")
    to = "accountant" if choice == "ask" else "worker" if question and role == "accountant" else ""
    people.log(choice, invoice, note, to)
    return JSONResponse({"saved": True})


def told(entry: dict) -> dict:
    """A line of the history, in words."""
    result = RESULTS.get(entry["invoice"])
    x = (result or {}).get("extraction")
    return {
        "date": entry["at"][:10],
        "day": results.long_date(entry["at"][:10]),
        "time": entry["at"][11:16],
        "name": people.NAMES[entry["by"]],
        "action": t(people.ACTIONS[entry["action"]]),
        "note": entry["note"],
        "about": (x and x["issuer"]["name"]) or t("Unknown vendor") if result else "",
        "amount": f"{x['currency'] or ''} {results.money(x['total'])}" if x and x["total"] else "",
        "href": f"/invoice/{entry['invoice']}" if result else "/payments",
    }


def history(request: Request) -> Response:
    entries = [told(entry) for entry in reversed(people.HISTORY)]
    return templates.TemplateResponse(request, "history.html", {"entries": entries})


def news(request: Request) -> Response:
    """What happened since the page was loaded, and which of it the current person has to know."""
    new = people.HISTORY[request.path_params["seen"] :]
    mine = [told(entry) for entry in new if entry["to"] == people.current.get()]
    return JSONResponse({"seen": len(people.HISTORY), "news": mine})


def with_fields() -> list[dict]:
    return [result for result in list(RESULTS.values()) if result.get("extraction")]


def pay(request: Request) -> Response:
    """The invoices that are ready, and the bank files that were made before."""
    chosen, left = payments.sort_out(invoices("ready"))
    today, days = datetime.now().date(), defaultdict(list)
    for result in chosen:
        days[payments.pay_on(result, today).isoformat()].append(result)
    files = payments.made()
    for file in files:
        file["sum"] = sums([RESULTS[i] for i in file["invoices"] if i in RESULTS])
    context = {
        "count": len(chosen),
        "total": sums(chosen),
        "days": [(day, len(found), sums(found)) for day, found in sorted(days.items())],
        "left": left,
        "files": files,
        "account": os.environ.get("PAYER_IBAN") or (files[0]["account"] if files else ""),
    }
    return templates.TemplateResponse(request, "payments.html", context)


async def make_payments(request: Request) -> Response:
    """The worker prepares a bank file, and the accountant approves it or sends it back."""
    asked, role = await asked_here(request), people.current.get()
    files = {file["name"]: file for file in payments.made()}
    if "account" not in asked:
        name = asked.get("approve") or asked.get("back")
        if name not in files:
            raise HTTPException(404)
        if role != "accountant" and ("approve" in asked or files[name].get("approved")):
            raise HTTPException(403)
        if "approve" in asked:
            payments.approve(name)
        else:
            payments.take_back(name)
        people.log(
            "approve" if "approve" in asked else "back",
            to="worker" if role == "accountant" else "",
        )
        answer = {"done": True}
    elif role != "worker":
        raise HTTPException(403)  # nobody approves a file of their own
    elif account := payments.account_to_pay_from(str(asked["account"])):
        chosen, _ = payments.sort_out(invoices("ready"))
        if not chosen:
            return JSONResponse({"problem": t("No invoice is waiting to be paid.")})
        theirs = {payments.compact(r["extraction"]["payment"]["iban"] or "") for r in with_fields()}
        if account in theirs:
            return JSONResponse({"problem": t("This account belongs to a vendor. Enter your own.")})
        answer = {"name": payments.make(chosen, account)}
        people.log(
            "file",
            note=f"{t('{count} invoices', count=len(chosen))}, {sums(chosen)}",
            to="accountant",
        )
    else:
        return JSONResponse({"problem": t("This is not a valid Swiss IBAN.")})
    SENT.clear()
    SENT.update(payments.in_a_file())
    return JSONResponse(answer)


def payment_file(request: Request) -> Response:
    """Only files that were made here are served, so a name never reaches the disk unchecked."""
    name, kind = request.path_params["name"], request.path_params["kind"]
    file = next((file for file in payments.made() if file["name"] == name), None)
    if file is None or kind not in ("xml", "xlsx"):
        raise HTTPException(404)
    if kind == "xml":
        if not file.get("approved"):
            raise HTTPException(403)
        content, media = (payments.FOLDER / f"{name}.xml").read_bytes(), "application/xml"
    else:
        chosen = [RESULTS[i] for i in file["invoices"] if i in RESULTS]
        content = payments.excel_list(chosen, datetime.fromisoformat(file["at"]).date())
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    headers = {"Content-Disposition": f'attachment; filename="{name}.{kind}"'}
    return Response(content, media_type=media, headers=headers)


async def add_invoice(request: Request) -> Response:
    """Take a new invoice. It is read in the background, so that hundreds can be added at once."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > arrivals.LARGEST:
            break
    query = request.query_params
    await run_in_threadpool(
        take, bytes(content), query.get("name", "")[:120], query.get("batch", "")
    )
    return Response(status_code=204)


def take(content: bytes, file: str, batch: str) -> None:
    try:
        name, problem = arrivals.save(content, [r["id"] for r in invoices("all")]), ""
    except arrivals.NotPossible as error:
        name, problem = f"problem-{time.time_ns()}", str(error)
    with ARRIVING:
        if batch != NEW["batch"]:
            if not any(entry["state"] == "waiting" for entry in NEW["files"].values()):
                NEW["files"].clear()
            NEW["batch"] = batch
            people.log("new")
        if NEW["files"].get(name, {}).get("state") == "waiting":
            return  # the same file twice
        state = "problem" if problem else "done" if name in SENT else "waiting"
        NEW["files"][name] = {"file": file, "state": state, "problem": problem}
    if state == "waiting":
        READERS.submit(read_new, name, words.current.get())


def read_pages_aside(how: Callable, pdf: Path) -> None:
    """Let another process read the pages, so that the site itself stays quick."""
    for last_try in (False, True):
        with ARRIVING:
            if "pool" not in PAGES:
                PAGES["pool"] = ProcessPoolExecutor(3, initializer=start_reader, initargs=(4,))
            pool = PAGES["pool"]
        try:
            pool.submit(how, pdf).result()
            return
        except BrokenProcessPool:  # a file made the OCR crash: the others must still be read
            with ARRIVING:
                if PAGES.get("pool") is pool:
                    del PAGES["pool"]
            if last_try:
                raise


def read_new(name: str, language: str = "en") -> None:
    """Read a new invoice and decide on it, as `panky.run` does: a busy AI server is asked again."""
    for pause in (0, 10, 30):
        time.sleep(pause)
        try:
            result = tricks.check(name, read_pages_aside)
            break
        except Exception as error:  # noqa: BLE001 - the next invoices are read all the same
            print(f"{name} not read: {error!r}", file=sys.stderr)
    else:
        NEW["files"][name]["state"] = "failed"
        return
    arrivals.name_foreign_vat(result, ocr.document_text(results.find_pdf(name)))
    with ARRIVING:  # one after the other, so that two scans of an invoice are not both paid
        others = [r for r in with_fields() if r["id"] != name and not r["id"].startswith("rt-")]
        arrivals.refuse_if_twice(result, [r for r in others if pile(r) in ("ready", "sent")])
        result["arrived"] = time.time()
        RESULTS[name] = result
        arrivals.remember(result)
        NEW["files"][name]["state"] = "done"
    pages = read_pages(results.find_pdf(name))
    if f"{translate.invoice_language(pages)}-{language}" in translate.translations():
        for page in range(len(pages)):
            drawing(name, page, language)  # translated by the time somebody opens it


def new_rows() -> list[dict]:
    """What was dropped last, and what was decided on it."""
    verdicts = {"ready": t("Pay"), "unsure": t("Not sure"), "sent": t("In a bank file")}
    rows = []
    for name, entry in list(NEW["files"].items()):
        row = {"file": entry["file"], "state": entry["state"], "verdict": entry["problem"]}
        if entry["state"] == "failed":
            row["verdict"] = t("That did not work. Please try again.")
        elif entry["state"] == "done":
            result = RESULTS[name]
            waits = pile(result)
            row["verdict"] = verdicts.get(waits, t("Don’t pay"))
            if waits in ("stopped", "unsure"):
                row["verdict"] += (
                    f": {', '.join(t(tag) for tag in results.tags(result['reasons']))}"
                )
            row["vendor"] = result["extraction"]["issuer"]["name"] or t("Unknown vendor")
            row["href"], row["pile"] = f"/invoices?show={waits}#{name}", waits
        rows.append(row)
    return rows


def new_invoices(request: Request) -> Response:
    """How far the reading is."""
    rows = new_rows()
    read = sum(row["state"] != "waiting" for row in rows)
    sent = request.query_params.get("sent", "")  # some are still on their way
    count = max(len(rows), int(sent) if sent.isdecimal() else 0)
    text = t("{read} of {count} read", read=read, count=count)
    return JSONResponse({"rows": rows, "read": read, "count": count, "text": text})


def our_mistakes(request: Request) -> Response:
    """Our Kaggle score, and what we got wrong where the right answers are known."""
    known = [r for r in invoices("all") if r["id"] in mistakes.answers()]
    wrong, right, misread = [], 0, 0
    for result in known:
        fields = [mistakes.FIELDS[field][0] for field, *_ in mistakes.wrong_values(result)]
        misread += len(fields)
        if mistakes.decided_wrong(result):
            fields.insert(0, "Wrong decision")
        else:
            right += 1
        if fields:
            wrong.append((result, fields))
    wrong.sort(key=lambda found: "Wrong decision" not in found[1])
    context = {"scores": mistakes.kaggle_scores(), "wrong": wrong, "count": len(known)}
    context |= {"right": right, "misread": misread}
    return templates.TemplateResponse(request, "mistakes.html", context)


def one_mistake(request: Request) -> Response:
    result = get_result(request)
    if result["id"] not in mistakes.answers():
        raise HTTPException(404)
    context = {
        "result": result,
        "pane": "pane" in request.query_params,
        "decided_wrong": mistakes.decided_wrong(result),
        "notes": mistakes.explained(result),
        "pages": range(ocr.page_count(results.find_pdf(result["id"]))),
    }
    return templates.TemplateResponse(request, "mistake.html", context)


def mistake_marks(request: Request) -> Response:
    result = get_result(request)
    if result["id"] not in mistakes.answers():
        raise HTTPException(404)
    pages = read_pages(results.find_pdf(result["id"]))
    return JSONResponse(mistakes.right_places(result, pages))


async def question(request: Request) -> Response:
    asked = (await request.body())[:2000].decode(errors="replace").strip()
    return JSONResponse(await run_in_threadpool(answer, asked) if asked else {})


def answer(asked: str) -> dict:
    """What was asked for, looked up and added up by code."""
    try:
        search = ask.understand(asked)
    except Exception as error:  # noqa: BLE001 - the AI server may be down
        print(f"Question not understood: {error!r}", file=sys.stderr)
        return {"text": t("That did not work. Please try again."), "labels": [], "rows": []}
    if search["about"] == "something_else":
        text = t("I can only answer questions about the invoices and past payments.")
        return {"text": text, "labels": [], "rows": []}
    known = invoices("all")
    if search["about"] == "past_payments":
        paid = ask.past_payments(search["vendor"], known)
        text = t("Nothing was paid before.")
        if paid:
            text = t("Paid {count} times", count=len(paid)) if len(paid) > 1 else t("Paid once")
            text += f": {ask.sums([p[1:3] for p in paid])}"
        rows = [
            {
                "name": p[0],
                "amount": f"{p[1]} {results.money(p[2])}",
                "note": results.long_date(p[3]),
            }
            for p in paid[:100]
        ]
        return {"text": text, "labels": ask.labels(search), "rows": rows}
    piles = [(r, pile(r)) for r in known]
    found = ask.find(search, piles, date.today())
    # With nothing else asked for, any status would be every invoice.
    if not found and search | {"status": "any"} != ask.NONE:
        search["status"] = "any"
        found = ask.find(search, piles, date.today())
    text = t("No invoice fits.")
    if found:
        text = t("{count} invoices", count=len(found)) if len(found) > 1 else t("1 invoice")
        fields = [r["extraction"] for r, _ in found]
        if total := ask.sums([(x["currency"], x["total"]) for x in fields]):
            text += f": {total}"
    rows = []
    for result, waits in found[:100]:
        x = result["extraction"]
        note = ", ".join(t(tag) for tag in results.tags(result["reasons"]))
        rows.append(
            {
                "name": x["issuer"]["name"] or t("Unknown vendor"),
                "amount": f"{x['currency'] or ''} {results.money(x['total'])}".strip(),
                "note": note or t("Pay"),
                "pile": waits,
                "href": f"/invoices?show={waits}#{result['id']}",
            }
        )
    return {"text": text, "labels": ask.labels(search), "rows": rows}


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
            {"problem": t("There is no room for that on this invoice. Try another one.")}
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
        RESULTS[name] = tricks.check(name, read_pages_aside)
    except Exception as error:  # noqa: BLE001 - the AI server may be down; the demo goes on and says so
        print(f"Live check failed: {error!r}", file=sys.stderr)
        saved = tricks.SAVED[trick]
        if saved not in RESULTS:
            return JSONResponse({"problem": t("The AI server did not answer. Please try again.")})
        sentence = t(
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
    pdf = results.find_pdf(invoice_id)
    file = drawn_before(pdf.name, pdf.stat().st_mtime_ns, page)
    if not file.exists():
        keep(file, jpeg(Image.fromarray(ocr.render(pdf, page, 2.0))))
    return file.read_bytes()


def drawn_before(*made_from: object) -> Path:
    """Where the page drawn from exactly this is kept, so that it is only drawn once."""
    text = json.dumps(made_from, sort_keys=True, default=str)
    return DRAWN / f"{sha256(text.encode()).hexdigest()}.jpg"


def keep(file: Path, content: bytes) -> None:
    """Under its name only once it is complete, as somebody else may be about to read it."""
    file.parent.mkdir(parents=True, exist_ok=True)
    half = file.with_name(f"{uuid4().hex}.half")
    half.write_bytes(content)
    half.replace(file)


def translated_page(invoice_id: str, page: int, language: str) -> tuple[bytes, list[dict]]:
    """The page with its text in another language, and where its lines are now."""
    try:
        return drawing(invoice_id, page, language).result()
    except Exception:
        drawing.cache_clear()  # so that the next request tries again
        raise


@lru_cache(maxsize=200)
def drawing(invoice_id: str, page: int, language: str) -> Future:
    """Starts to draw the page, once for all who need it."""
    return ARTISTS.submit(draw, invoice_id, page, language)


def draw(invoice_id: str, page: int, language: str) -> tuple[bytes, list[dict]]:
    pdf, result = results.find_pdf(invoice_id), RESULTS[invoice_id]
    boxes = page_boxes(pdf, page)
    file = drawn_before(ARTISTS_RULES, pdf.stat().st_mtime_ns, result, boxes, page, language)
    places = file.with_suffix(".json")
    if file.exists():
        return file.read_bytes(), json.loads(places.read_text(encoding="utf-8"))
    original = translate.invoice_language(read_pages(pdf))
    complete = translate.learn(boxes, translate.own_names(result), original, language)
    image = Image.fromarray(ocr.render(pdf, page, 2.0)).convert("RGB")
    boxes = repaint.paint(image, result, boxes, original, language)
    drawn = jpeg(image)
    if complete:
        keep(places, json.dumps(boxes, default=float).encode())
        keep(file, drawn)
    else:
        drawing.cache_clear()  # drawn again, with the missing lines, when it is opened again
    return drawn, boxes


def jpeg(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=88)
    return buffer.getvalue()


def wanted_language(request: Request) -> str:
    language = request.query_params.get("to", "")
    return language if language in words.LANGUAGES else ""


def page_image(request: Request) -> Response:
    result, page = get_result(request), request.path_params["page"]
    if page >= ocr.page_count(results.find_pdf(result["id"])):
        raise HTTPException(404)
    if language := wanted_language(request):
        image, _ = translated_page(result["id"], page, language)
    else:
        image = page_jpeg(result["id"], page)
    headers = {"Cache-Control": "max-age=3600"}
    return Response(image, media_type="image/jpeg", headers=headers)


def read_pages(pdf: Path) -> list[list[dict]]:
    return [page_boxes(pdf, page) for page in range(ocr.page_count(pdf))]


def invoice_marks(request: Request) -> Response:
    result = get_result(request)
    pages = read_pages(results.find_pdf(result["id"]))
    if language := wanted_language(request):
        pages = [translated_page(result["id"], page, language)[1] for page in range(len(pages))]
    return JSONResponse(results.marks(result, pages))


class InTheirLanguage:
    """Every request is answered in the language and for the person picked on the site."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            cookies = HTTPConnection(scope).cookies
            picked, role = cookies.get("lang"), cookies.get("role")
            words.current.set(picked if picked in words.LANGUAGES else "en")
            people.current.set(role if role in people.NAMES else "worker")
        await self.app(scope, receive, send)


templates.env.globals["piles"] = piles
app = Starlette(
    middleware=[Middleware(InTheirLanguage)],
    routes=[
        Route("/", home),
        Route("/invoices", review),
        Route("/invoice/{id}", invoice),
        Route("/invoice/{id}/page/{page:int}.jpg", page_image),
        Route("/invoice/{id}/marks", invoice_marks),
        Route("/invoice/{id}/decision", decide, methods=["POST"]),
        Route("/history", history),
        Route("/news/{seen:int}", news),
        Route("/payments", pay),
        Route("/payments", make_payments, methods=["POST"]),
        Route("/payments/{name}.{kind}", payment_file),
        Route("/mistakes", our_mistakes),
        Route("/mistakes/{id}", one_mistake),
        Route("/mistakes/{id}/marks", mistake_marks),
        Route("/ask", question, methods=["POST"]),
        Route("/new", new_invoices),
        Route("/new", add_invoice, methods=["POST"]),
        Route("/trick", trick_page),
        Route("/trick", send_trick, methods=["POST"]),
        Route("/trick/{id}/check", check_trick, methods=["POST"]),
        Route("/trick/{id}", waiting),
        Route("/trick/{id}/page.jpg", waiting),
        Mount("/static", StaticFiles(directory=HERE / "static")),
    ],
)


if __name__ == "__main__":
    full_speed()
    for left in arrivals.FOLDER.glob("*.pdf"):  # not read yet when the site was stopped
        if left.stem not in RESULTS:
            NEW["files"][left.stem] = {"file": left.name, "state": "waiting", "problem": ""}
            READERS.submit(read_new, left.stem)
    if not RESULTS:
        sys.exit("No results yet. Run: uv run python -m panky.run --split train --limit 20")
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=8000, log_level="warning")

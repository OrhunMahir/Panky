"""Who uses the site, what they may decide, and what everybody did.

The two people are for the demo and are picked with a click, without a password: a company would
connect its own logins here. What they may do is checked on the server.
"""

import json
from contextvars import ContextVar
from datetime import datetime

import results

NAMES = {"worker": "Ophelia", "accountant": "Horatio"}
ROLES = {"worker": "Worker", "accountant": "Accountant"}
ACTIONS = {
    "ask": "Asked the accountant",
    "pay": "Decided to pay",
    "not_pay": "Decided not to pay",
    "": "Undid the decision",
    "file": "Prepared a bank file",
    "approve": "Approved the bank file",
    "back": "Took the bank file back",
    "new": "Added new invoices",
}
current: ContextVar[str] = ContextVar("role", default="worker")

HISTORY_FILE = results.ROOT / "logs" / "history.jsonl"  # only ever added to
HISTORY: list[dict] = (
    [json.loads(line) for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines()]
    if HISTORY_FILE.exists()
    else []
)


def choices(role: str, result: dict, decision: dict | None) -> list[str]:
    """What this person may decide now; "" takes a decision back.

    A worker can stop a payment, but only the accountant can pay what was refused.
    """
    asked = decision is not None and decision["disposition"] == "ask"
    if decision and not (asked and role == "accountant"):
        return [""] if role in ("accountant", decision.get("by", "worker")) else []
    if role == "worker":
        return ["not_pay", "ask"]
    return ["not_pay", "pay"] if asked or result["disposition"] != "pay" else ["not_pay"]


def log(action: str, invoice: str = "", note: str = "", to: str = "") -> None:
    """Write down what the current person did. Whoever it is for is told at once."""
    entry = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "by": current.get(),
        "action": action,
        "invoice": invoice,
        "note": note,
        "to": to,
    }
    HISTORY.append(entry)
    HISTORY_FILE.parent.mkdir(exist_ok=True)
    with HISTORY_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")

"""Business filings: what forming and keeping the company cost (qb-fork).

Feeds the Business filings page, which replaces paid formation services
(ZenBusiness, LegalZoom and the like) with state checklists and document
templates. It reads legal and formation spending and how long a paid
registered (statutory) agent service runs, and keeps the compliance and tax
checklist: a finished item is a `custom "tax-done" "<task id>" "<note>"`
entry dated the day it was done, so the checklist lives in the books.
"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal
from typing import cast
from typing import TYPE_CHECKING

from beancount.core import data
from beancount.parser.grammar import ValueType
from msgspec import Struct

from fava.beans.funcs import hash_entry
from fava.context import g
from fava.core.file import get_entry_slice
from fava.json_api import api_endpoint
from fava.json_api import ValidationError
from fava.util.date import local_today

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Mapping

    from fava.beans.abc import Custom
    from fava.beans.abc import Directive
    from fava.beans.abc import Transaction

#: Custom entry type marking a checklist item done.
DONE_TYPE = "tax-done"
_TASK_ID = re.compile(r"^[a-z0-9][a-z0-9:._-]{0,79}$")

#: Accounts under this one count as legal and formation spending.
LEGAL_ACCOUNT = "Expenses:Legal"

#: Formation and registered-agent services, matched in the payee.
PROVIDERS = (
    "zenbusiness",
    "legalzoom",
    "northwest registered agent",
    "bizee",
    "incfile",
    "rocket lawyer",
    "swyft",
    "tailor brands",
    "arizona statutory agent",
)

_DATE = r"(\d{4}-\d{2}-\d{2})"
_PERIOD = re.compile(rf"{_DATE}\s*(?:to|-|\u2013)\s*{_DATE}")
_AGENT = re.compile(r"\b(?:registered|statutory)\s+agent\b", re.IGNORECASE)


class QbFormationRow(Struct, frozen=True):
    """A transaction with legal or formation spending."""

    entry_hash: str
    date: datetime.date
    payee: str
    narration: str
    #: Sum of the matching postings (legal accounts, or all expenses for
    #: a known provider).
    amount: Decimal
    currency: str
    account: str
    #: The `document` metadata (a receipt file name), if any.
    document: str
    #: True when the narration mentions a registered or statutory agent.
    agent: bool
    #: End of the `service_period` metadata ("2025-01-13 to 2026-01-13").
    paid_through: datetime.date | None


class QbTaskDone(Struct, frozen=True):
    """A checklist item marked done."""

    entry_hash: str
    task: str
    date: datetime.date
    note: str


class QbFormation(Struct, frozen=True):
    """Legal and formation spending, oldest first, and finished tasks."""

    today: datetime.date
    rows: list[QbFormationRow]
    #: Latest end of a paid registered-agent service period, if any.
    agent_paid_through: datetime.date | None
    done: list[QbTaskDone]


def _is_legal(account: str) -> bool:
    return account == LEGAL_ACCOUNT or account.startswith(f"{LEGAL_ACCOUNT}:")


def _is_provider(payee: str) -> bool:
    name = payee.casefold()
    return any(p in name for p in PROVIDERS)


def _paid_through(meta: Mapping[str, object]) -> datetime.date | None:
    match = _PERIOD.search(str(meta.get("service_period", "")))
    if match is None:
        return None
    try:
        return datetime.date.fromisoformat(match.group(2))
    except ValueError:
        return None


def _row(entry: Transaction) -> QbFormationRow | None:
    provider = _is_provider(entry.payee or "")
    postings = [
        p
        for p in entry.postings
        if _is_legal(p.account)
        or (provider and p.account.startswith("Expenses:"))
    ]
    if not postings or postings[0].units is None:
        return None
    currency = postings[0].units.currency
    amount = sum(
        (
            p.units.number
            for p in postings
            if p.units is not None
            and p.units.currency == currency
            and isinstance(p.units.number, Decimal)
        ),
        Decimal(0),
    )
    document = entry.meta.get("document", "")
    return QbFormationRow(
        entry_hash=hash_entry(entry),
        date=entry.date,
        payee=entry.payee or "",
        narration=entry.narration or "",
        amount=amount,
        currency=currency,
        account=postings[0].account,
        document=document if isinstance(document, str) else "",
        agent=bool(_AGENT.search(entry.narration or "")),
        paid_through=_paid_through(entry.meta),
    )


@api_endpoint
def get_qb_formation() -> QbFormation:
    """Legal and formation spending across all dates, oldest first."""
    g.ledger.changed()
    rows = [
        row
        for entry in g.ledger.all_entries_by_type.Transaction
        if (row := _row(entry)) is not None
    ]
    agent_dates = [r.paid_through for r in rows if r.agent and r.paid_through]
    return QbFormation(
        local_today(),
        rows,
        max(agent_dates) if agent_dates else None,
        [
            QbTaskDone(
                hash_entry(c),
                str(c.values[0].value),
                c.date,
                str(c.values[1].value) if len(c.values) > 1 else "",
            )
            for c in _done_entries()
        ],
    )


def _done_entries() -> list[Custom]:
    return [
        c for c in g.ledger.all_entries_by_type.Custom if c.type == DONE_TYPE
    ]


@api_endpoint
def put_qb_task_done(task: str, date: str, note: str = "") -> str:
    """Mark a checklist item done on a date."""
    ledger = g.ledger
    ledger.changed()
    if not _TASK_ID.match(task):
        msg = "that isn't a checklist item"
        raise ValidationError(msg)
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError:
        msg = "the date looks like 2026-01-31"
        raise ValidationError(msg) from None
    if any(str(c.values[0].value) == task for c in _done_entries()):
        msg = "that item is already marked done"
        raise ValidationError(msg)
    values = [ValueType(task, str)]
    text = " ".join(note.split())
    if text:
        values.append(ValueType(text, str))
    entry = data.Custom({}, day, DONE_TYPE, values)
    ledger.file.insert_entries([cast("Directive", entry)])
    return f"Marked done on {day}."


@api_endpoint
def delete_qb_task_done(entry_hash: str) -> str:
    """Undo a done mark."""
    ledger = g.ledger
    ledger.changed()
    entry = next(
        (c for c in _done_entries() if hash_entry(c) == entry_hash), None
    )
    if entry is None:
        msg = "that done mark isn't in the books (any more)"
        raise ValidationError(msg)
    sha256sum = get_entry_slice(entry).sha256sum
    ledger.file.delete_entry_slice(entry_hash, sha256sum)
    return "Marked not done."

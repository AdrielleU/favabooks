"""Income tax owed and paid, from the books (qb-fork).

Feeds the Business filings → Owed & paid tab. The estimate itself runs in
the browser (frontend/src/qb/business/tax_engine.ts, ported from
TaxAssistUS); this module supplies its inputs and the payments:

- The year's business income and expenses, straight from the ledger.
- Personal inputs the books don't hold (filing status, W-2 wages, last
  year's tax), kept as one `custom "tax-inputs" "<year>"` entry per year
  with string metadata.
- Income tax payments: postings to `Equity:Owner:Draws:Taxes:<Federal or
  state>` (the owner's personal tax, so a draw, not a business expense),
  with `tax_year`, `tax_kind` and `tax_task` metadata. Recorded here, or
  classified from bank imports that look like IRS or state payments.
"""

from __future__ import annotations

import datetime
import re
from decimal import Decimal
from decimal import InvalidOperation
from typing import cast
from typing import TYPE_CHECKING

from beancount.core import data
from beancount.parser.grammar import ValueType
from msgspec import Struct

from fava.beans import create
from fava.beans.funcs import hash_entry
from fava.context import g
from fava.core.file import get_entry_slice
from fava.helpers import FavaAPIError
from fava.json_api import api_endpoint
from fava.json_api import ValidationError
from fava.qb_close import check_open
from fava.qb_close import closed_through
from fava.qb_taxforms import QbTaxForm  # noqa: TC001 (msgspec)
from fava.qb_taxforms import tax_forms
from fava.util.date import local_today

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Iterable

    from fava.beans.abc import Directive
    from fava.beans.abc import Transaction

#: Income tax payments are draws to accounts under this one.
TAX_ROOT = "Equity:Owner:Draws:Taxes"
#: Counter account for a tax paid with personal money (nets out in equity).
PERSONAL = "Equity:Owner:Contributions"
FEDERAL = "Federal"
STATES = {"AZ": "Arizona"}
PAYEES = {FEDERAL: "IRS", "Arizona": "Arizona Department of Revenue"}

INPUTS_TYPE = "tax-inputs"
#: Personal inputs the estimate takes (all kept as strings).
INPUT_KEYS = frozenset(
    {
        "status",
        "dependents",
        "age65",
        "wages",
        "fed_withheld",
        "state_withheld",
        "interest",
        "ord_div",
        "qual_div",
        "st_gain",
        "lt_gain",
        "other_income",
        "biz_adjust",
        "hsa_direct",
        "student_loan_interest",
        "other_adjustments",
        "itemized",
        "prior_fed_tax",
        "prior_state_tax",
        "prior_agi_over_150k",
    }
)

KINDS = {
    "est-q1": "estimated tax, 1st quarter",
    "est-q2": "estimated tax, 2nd quarter",
    "est-q3": "estimated tax, 3rd quarter",
    "est-q4": "estimated tax, 4th quarter",
    "balance": "tax balance due",
    "extension": "extension payment",
}

#: Bank descriptions of federal and state income tax payments.
_FEDERAL_RE = re.compile(
    r"\b(?:IRS|USATAXPYMT|US\s*TREASURY|EFTPS)\b", re.IGNORECASE
)
_STATE_RE = re.compile(
    r"\b(?:AZ\s*DEPT|ARIZONA\s+DEP(?:ARTMEN)?T|ADOR|AZ\s*DOR|AZTAXES|"
    r"DEPT\s+OF\s+REVENUE|DEPARTMENT\s+OF\s+REVENUE)\b",
    re.IGNORECASE,
)
#: Bank-side accounts: the other posting is what gets reclassified.
_MONEY = ("Assets:", "Liabilities:")
#: How far back to look for unclassified tax payments.
CANDIDATE_DAYS = 800


class QbTaxBooks(Struct, frozen=True):
    """A year's business totals (positive numbers)."""

    income: Decimal
    expenses: Decimal
    #: Part of `expenses` still in Expenses:Uncategorized.
    uncategorized: Decimal
    #: Transactions flagged `!` (not reviewed) in the year.
    to_review: int


class QbTaxPayment(Struct, frozen=True):
    """An income tax payment in the books."""

    entry_hash: str
    date: datetime.date
    #: "federal" or a state code ("AZ").
    jurisdiction: str
    kind: str
    tax_year: int
    #: Checklist task the payment completes ("fed-est-q1:2026"), or "".
    task: str
    amount: Decimal
    payee: str
    narration: str
    document: str
    confirmation: str
    #: True when tax_year was guessed from the date (no metadata).
    guessed: bool


class QbTaxCandidate(Struct, frozen=True):
    """A bank transaction that looks like an income tax payment."""

    entry_hash: str
    date: datetime.date
    payee: str
    narration: str
    amount: Decimal
    account: str
    #: Best guess: "federal" or a state code.
    jurisdiction: str


class QbTaxes(Struct, frozen=True):
    """Everything the Owed & paid tab needs for one tax year."""

    year: int
    years: list[int]
    today: datetime.date
    currency: str
    books: QbTaxBooks
    prior_books: QbTaxBooks
    inputs: dict[str, str]
    prior_inputs: dict[str, str]
    payments: list[QbTaxPayment]
    candidates: list[QbTaxCandidate]
    #: Bank and card accounts (and personal money) to pay from.
    pay_from: list[str]
    #: Checked W-2s, 1099s and 1098s for this year and last.
    forms: list[QbTaxForm]


class QbTaxRecorded(Struct, frozen=True):
    """A recorded payment's entry (to attach the confirmation to)."""

    entry_hash: str


# --- Reading -------------------------------------------------------------


def _number(units: object) -> Decimal:
    number = getattr(units, "number", None)
    return number if isinstance(number, Decimal) else Decimal(0)


def _books(year: int) -> QbTaxBooks:
    income = expenses = uncategorized = Decimal(0)
    to_review = 0
    for txn in g.ledger.all_entries_by_type.Transaction:
        if txn.date.year != year:
            continue
        if txn.flag == "!":
            to_review += 1
        for posting in txn.postings:
            number = _number(posting.units)
            if posting.account.startswith("Income:"):
                income -= number
            elif posting.account.startswith("Expenses:"):
                expenses += number
                if posting.account.startswith("Expenses:Uncategorized"):
                    uncategorized += number
    return QbTaxBooks(income, expenses, uncategorized, to_review)


def _inputs_entries(year: int) -> list[Directive]:
    return [
        c
        for c in g.ledger.all_entries_by_type.Custom
        if c.type == INPUTS_TYPE and str(c.values[0].value) == str(year)
    ]


def _inputs(year: int) -> dict[str, str]:
    entries = _inputs_entries(year)
    if not entries:
        return {}
    return {
        key: str(value)
        for key, value in entries[-1].meta.items()
        if key in INPUT_KEYS
    }


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _jurisdiction(account: str) -> str:
    leaf = account[len(TAX_ROOT) + 1 :].split(":", maxsplit=1)[0]
    if leaf == FEDERAL:
        return "federal"
    return next((c for c, n in STATES.items() if n == leaf), leaf)


def _payment(txn: Transaction) -> QbTaxPayment | None:
    postings = [
        p for p in txn.postings if p.account.startswith(f"{TAX_ROOT}:")
    ]
    if not postings:
        return None
    raw_year = _text(txn.meta.get("tax_year"))
    guessed = not raw_year.isdigit()
    document = txn.meta.get("document", "")
    return QbTaxPayment(
        entry_hash=hash_entry(txn),
        date=txn.date,
        jurisdiction=_jurisdiction(postings[0].account),
        kind=_text(txn.meta.get("tax_kind")),
        tax_year=txn.date.year if guessed else int(raw_year),
        task=_text(txn.meta.get("tax_task")),
        amount=sum((_number(p.units) for p in postings), Decimal(0)),
        payee=txn.payee or "",
        narration=txn.narration or "",
        document=document if isinstance(document, str) else "",
        confirmation=_text(txn.meta.get("confirmation")),
        guessed=guessed,
    )


def _candidate(
    txn: Transaction, since: datetime.date
) -> QbTaxCandidate | None:
    if txn.date < since or _text(txn.meta.get("tax_payment")) == "no":
        return None
    text = f"{txn.payee or ''} {txn.narration or ''}"
    federal = _FEDERAL_RE.search(text)
    if not federal and not _STATE_RE.search(text):
        return None
    others = [p for p in txn.postings if not p.account.startswith(_MONEY)]
    if len(others) != 1 or others[0].account.startswith(TAX_ROOT):
        return None
    return QbTaxCandidate(
        entry_hash=hash_entry(txn),
        date=txn.date,
        payee=txn.payee or "",
        narration=txn.narration or "",
        amount=_number(others[0].units),
        account=others[0].account,
        jurisdiction="federal" if federal else "AZ",
    )


def _pay_from() -> list[str]:
    accounts = sorted(
        name
        for name, details in g.ledger.accounts.items()
        if name.startswith(_MONEY)
        and details.close_date is None
        and name in g.ledger.accounts
    )
    return [*accounts, PERSONAL]


@api_endpoint
def get_qb_taxes(year: int = 0) -> QbTaxes:
    """Books totals, inputs, payments and likely payments for a tax year."""
    ledger = g.ledger
    ledger.changed()
    today = local_today()
    year = year or today.year
    txns = ledger.all_entries_by_type.Transaction
    since = today - datetime.timedelta(days=CANDIDATE_DAYS)
    payments = [p for t in txns if (p := _payment(t)) is not None]
    years = sorted(
        {t.date.year for t in txns} | {today.year, year},
        reverse=True,
    )
    return QbTaxes(
        year=year,
        years=years,
        today=today,
        currency=ledger.options["operating_currency"][0]
        if ledger.options["operating_currency"]
        else "USD",
        books=_books(year),
        prior_books=_books(year - 1),
        inputs=_inputs(year),
        prior_inputs=_inputs(year - 1),
        payments=payments,
        candidates=[
            c for t in txns if (c := _candidate(t, since)) is not None
        ],
        pay_from=_pay_from(),
        forms=tax_forms({year, year - 1}),
    )


# --- Writing -------------------------------------------------------------


def _date(value: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        msg = "the date looks like 2026-01-31"
        raise ValidationError(msg) from None


def _tax_account(jurisdiction: str) -> str:
    if jurisdiction == "federal":
        return f"{TAX_ROOT}:{FEDERAL}"
    if jurisdiction in STATES:
        return f"{TAX_ROOT}:{STATES[jurisdiction]}"
    msg = "pay to the IRS ('federal') or a state (e.g. 'AZ')"
    raise ValidationError(msg)


def _check_kind(kind: str, tax_year: int) -> None:
    if kind not in KINDS:
        msg = f"the payment is one of: {', '.join(KINDS)}"
        raise ValidationError(msg)
    if not 2000 <= tax_year <= 2100:
        msg = "the tax year looks like 2026"
        raise ValidationError(msg)


def _task(jurisdiction: str, kind: str, tax_year: int) -> str:
    if not kind.startswith("est-"):
        return ""
    prefix = "fed" if jurisdiction == "federal" else jurisdiction.lower()
    return f"{prefix}-{kind}:{tax_year}"


def _meta(
    jurisdiction: str, kind: str, tax_year: int, confirmation: str = ""
) -> dict[str, str]:
    meta = {"tax_year": str(tax_year), "tax_kind": kind}
    task = _task(jurisdiction, kind, tax_year)
    if task:
        meta["tax_task"] = task
    if confirmation.strip():
        meta["confirmation"] = " ".join(confirmation.split())
    return meta


def _narration(jurisdiction: str, kind: str, tax_year: int) -> str:
    who = "Federal" if jurisdiction == "federal" else STATES[jurisdiction]
    return f"{who} {KINDS[kind]}, {tax_year}"


def _opens(accounts: Iterable[str], day: datetime.date) -> list[Directive]:
    """Open directives for accounts the ledger doesn't have yet."""
    txns = g.ledger.all_entries_by_type.Transaction
    earliest = min([day, *(t.date for t in txns[:1])])
    return [
        cast("Directive", create.open({}, earliest, account, []))
        for account in dict.fromkeys(accounts)
        if account not in g.ledger.accounts
    ]


@api_endpoint
def put_qb_tax_payment(
    date: str,
    jurisdiction: str,
    kind: str,
    tax_year: int,
    amount: str,
    paid_from: str,
    confirmation: str = "",
) -> QbTaxRecorded:
    """Record an income tax payment (a draw to the tax account)."""
    ledger = g.ledger
    ledger.changed()
    day = _date(date)
    account = _tax_account(jurisdiction)
    _check_kind(kind, tax_year)
    try:
        number = Decimal(amount.replace(",", "").replace("$", "").strip())
    except InvalidOperation:
        number = Decimal(0)
    if number <= 0:
        msg = "the amount is a number above 0"
        raise ValidationError(msg)
    if paid_from != PERSONAL and paid_from not in ledger.accounts:
        msg = f"unknown account '{paid_from}'"
        raise ValidationError(msg)
    check_open([day])
    currency = (ledger.options["operating_currency"] or ["USD"])[0]
    meta = _meta(jurisdiction, kind, tax_year, confirmation)
    narration = _narration(jurisdiction, kind, tax_year)
    txn = create.transaction(
        cast("dict[str, object]", meta),  # type: ignore[arg-type]  # ty:ignore[invalid-argument-type]
        day,
        "*",
        PAYEES[account.rsplit(":", 1)[1]],
        narration,
        postings=[
            create.posting(account, create.amount(number, currency)),
            create.posting(paid_from, create.amount(-number, currency)),
        ],
    )
    ledger.file.insert_entries(
        [*_opens([account, paid_from], day), cast("Directive", txn)]
    )
    ledger.load_file()
    return QbTaxRecorded(
        next(
            hash_entry(t)
            for t in reversed(ledger.all_entries_by_type.Transaction)
            if t.date == day
            and t.narration == narration
            and _text(t.meta.get("tax_kind")) == kind
        )
    )


def _entry(entry_hash: str) -> Transaction:
    try:
        entry = g.ledger.get_entry(entry_hash)
    except FavaAPIError:
        msg = "that transaction isn't in the books (any more)"
        raise ValidationError(msg) from None
    closed = closed_through()
    if closed is not None and entry.date <= closed:
        msg = (
            f"the books are closed through {closed}; reopen them in "
            "Settings → Close books to change this"
        )
        raise ValidationError(msg)
    return cast("Transaction", entry)


@api_endpoint
def put_qb_tax_classify(
    entry_hash: str, jurisdiction: str, kind: str, tax_year: int
) -> str:
    """Turn a bank-imported transaction into an income tax payment."""
    ledger = g.ledger
    ledger.changed()
    account = _tax_account(jurisdiction)
    _check_kind(kind, tax_year)
    txn = _entry(entry_hash)
    candidate = _candidate(txn, datetime.date.min)
    if candidate is None:
        msg = "that transaction doesn't look like a tax payment"
        raise ValidationError(msg)
    opens = _opens([account], txn.date)
    if opens:
        ledger.file.insert_entries(opens)
        ledger.load_file()
        txn = _entry(entry_hash)
    entry_slice = get_entry_slice(txn)
    source, sha256sum = entry_slice.slice, entry_slice.sha256sum
    indent = " " * ledger.fava_options.indent
    first, _, rest = source.partition("\n")
    lines = "".join(
        f'{indent}{key}: "{value}"\n'
        for key, value in _meta(jurisdiction, kind, tax_year).items()
    )
    rest = re.sub(
        rf"^(\s+(?:\S\s+)?){re.escape(candidate.account)}(?=\s|$)",
        lambda m: m.group(1) + account,
        rest,
        count=1,
        flags=re.MULTILINE,
    )
    ledger.file.save_entry_slice(
        entry_hash, f"{first}\n{lines}{rest}", sha256sum
    )
    return f"Booked as {_narration(jurisdiction, kind, tax_year)}."


@api_endpoint
def put_qb_tax_dismiss(entry_hash: str) -> str:
    """Mark a look-alike transaction as not an income tax payment."""
    g.ledger.changed()
    _entry(entry_hash)
    g.ledger.file.insert_metadata(entry_hash, "tax_payment", "no")
    return "Won't suggest that one again."


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


@api_endpoint
def put_qb_tax_inputs(year: int, inputs: dict[str, str]) -> str:
    """Save the year's personal tax inputs (replaces the previous ones)."""
    ledger = g.ledger
    ledger.changed()
    unknown = sorted(set(inputs) - INPUT_KEYS)
    if unknown:
        msg = f"unknown inputs: {', '.join(unknown)}"
        raise ValidationError(msg)
    if not 2000 <= year <= 2100:
        msg = "the tax year looks like 2026"
        raise ValidationError(msg)
    meta = {
        key: " ".join(str(value).split())
        for key, value in sorted(inputs.items())
        if str(value).strip()
    }
    existing = _inputs_entries(year)
    if len(existing) == 1:
        # One write, so an auto-reload never sees the inputs missing.
        current = existing[0]
        sha256sum = get_entry_slice(current).sha256sum
        indent = " " * ledger.fava_options.indent
        source = f'{current.date} custom "{INPUTS_TYPE}" "{year}"\n' + "".join(
            f'{indent}{key}: "{_quote(value)}"\n'
            for key, value in meta.items()
        )
        ledger.file.save_entry_slice(
            hash_entry(current), source.rstrip("\n"), sha256sum
        )
    else:
        # None yet, or duplicates from hand edits: start clean.
        for old in reversed(existing):
            sha256sum = get_entry_slice(old).sha256sum
            ledger.file.delete_entry_slice(hash_entry(old), sha256sum)
        entry = data.Custom(
            cast("dict[str, object]", meta),
            datetime.date(year, 1, 1),
            INPUTS_TYPE,
            [ValueType(str(year), str)],
        )
        ledger.file.insert_entries([cast("Directive", entry)])
    return f"Saved {len(meta)} tax inputs for {year}."

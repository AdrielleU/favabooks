"""Contractors and 1099-NEC forms (qb-fork).

A contractor is a vendor you track for 1099-NEC: one
`custom "contractor" "<name>"` entry dated the day they started, with string
metadata (business name, entity type, last 4 of the TIN, address, W-9 file,
signed agreement, rate, other names they appear under in bank imports).
Only the last 4 digits of a TIN go in the ledger; the W-9 with the full
number stays in the ledger's private legal folder (`legal/w9/`).

Payments to a contractor are purchases whose vendor (the `vendor` metadata,
else the payee) is the contractor's name or one of their other names. What
left bank or cash accounts counts toward the 1099-NEC; card and payment-app
payments are reported by the card company or app on a 1099-K instead.

A filed form is a `custom "1099-filed" "<name>" "<tax year>"` entry dated the
day it was filed, with the amount, the method (IRIS, software) and the
confirmation.
"""

from __future__ import annotations

import datetime
from collections import Counter
from collections import defaultdict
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
from fava.qb_docs import bank_paid
from fava.qb_docs import vendor_of
from fava.util.date import local_today

if TYPE_CHECKING:  # pragma: no cover
    from fava.beans.abc import Custom
    from fava.beans.abc import Directive
    from fava.beans.abc import Transaction

CONTRACTOR_TYPE = "contractor"
FILED_TYPE = "1099-filed"
ZERO = Decimal(0)

FIELDS = frozenset(
    {
        "legal_name",
        "business_name",
        "entity",
        "tin_type",
        "tin_last4",
        "address",
        "email",
        "w9",
        "w9_date",
        "agreement",
        "rate",
        "status",
        "aliases",
        "e_delivery",
        "note",
    }
)
FILED_FIELDS = frozenset(
    {
        "amount",
        "withheld",
        "method",
        "confirmation",
        "recipient_sent",
        "note",
    }
)
#: Entity types; corporations generally don't get a 1099-NEC (except for
#: legal services).
ENTITIES = frozenset(
    {
        "individual",
        "llc-single",
        "llc-partnership",
        "partnership",
        "llc-c",
        "llc-s",
        "c-corp",
        "s-corp",
        "foreign",
        "other",
    }
)
CORPORATIONS = frozenset({"llc-c", "llc-s", "c-corp", "s-corp"})


class QbContractorPayment(Struct, frozen=True):
    """A payment to a contractor."""

    entry_hash: str
    date: datetime.date
    narration: str
    #: Paid from bank or cash: counts toward the 1099-NEC.
    nec: Decimal
    #: Paid by card or payment app (reported on a 1099-K instead).
    other: Decimal


class QbFiled(Struct, frozen=True):
    """A filed 1099-NEC."""

    entry_hash: str
    date: datetime.date
    fields: dict[str, str]


class QbContractor(Struct, frozen=True):
    """A contractor with their payments in the tax year."""

    entry_hash: str
    name: str
    start: datetime.date
    fields: dict[str, str]
    nec: Decimal
    other: Decimal
    payments: list[QbContractorPayment]
    #: Paid in any year (for contractors who stopped).
    total_all_years: Decimal
    filed: QbFiled | None


class QbPayee(Struct, frozen=True):
    """A vendor paid from the bank who isn't a tracked contractor yet."""

    name: str
    nec: Decimal
    payments: int
    category: str


class QbContractors(Struct, frozen=True):
    """Contractors and 1099 status for one tax year."""

    year: int
    years: list[int]
    today: datetime.date
    #: The 1099-NEC threshold for payments in `year`.
    threshold: Decimal
    currency: str
    contractors: list[QbContractor]
    #: Bank-paid vendors that may need a 1099 (not tracked yet).
    payees: list[QbPayee]


def threshold(year: int) -> Decimal:
    """1099-NEC threshold: $600 through 2025, $2,000 from 2026 (OBBBA)."""
    return Decimal(2000) if year >= 2026 else Decimal(600)


def _customs(kind: str) -> list[Custom]:
    return [
        c
        for c in g.ledger.all_entries_by_type.Custom
        if c.type == kind and c.values
    ]


def _fields(entry: Custom, allowed: frozenset[str]) -> dict[str, str]:
    return {
        key: str(value) for key, value in entry.meta.items() if key in allowed
    }


def names_of(name: str, fields: dict[str, str]) -> set[str]:
    """Every name a contractor's payments may appear under, casefolded."""
    names = [
        name,
        fields.get("legal_name", ""),
        fields.get("business_name", ""),
        *fields.get("aliases", "").replace(",", ";").split(";"),
    ]
    return {n.strip().casefold() for n in names if n.strip()}


def _expense(txn: Transaction) -> Decimal:
    expenses = g.ledger.options["name_expenses"]
    total = ZERO
    for posting in txn.postings:
        units = posting.units
        if (
            posting.account.startswith(f"{expenses}:")
            and units is not None
            and isinstance(units.number, Decimal)
        ):
            total += units.number
    return total


def _payment(txn: Transaction) -> QbContractorPayment | None:
    nec = bank_paid(txn)
    other = max(ZERO, _expense(txn) - nec)
    if not nec and not other:
        return None
    return QbContractorPayment(
        hash_entry(txn), txn.date, txn.narration or "", nec, other
    )


def _vendor_payments(
    year: int,
) -> tuple[dict[str, list[QbContractorPayment]], dict[str, Decimal]]:
    """Payments by casefolded vendor in `year`, and all-year totals."""
    in_year: dict[str, list[QbContractorPayment]] = defaultdict(list)
    all_years: dict[str, Decimal] = defaultdict(Decimal)
    income = g.ledger.options["name_income"]
    for txn in g.ledger.all_entries_by_type.Transaction:
        if any(p.account.startswith(f"{income}:") for p in txn.postings):
            continue
        payment = _payment(txn)
        if payment is None:
            continue
        vendor = vendor_of(txn).casefold()
        all_years[vendor] += payment.nec + payment.other
        if txn.date.year == year:
            in_year[vendor].append(payment)
    return in_year, all_years


def _payees(
    year: int,
    tracked: set[str],
    payments: dict[str, list[QbContractorPayment]],
) -> list[QbPayee]:
    """Vendors paid at least $100 from the bank in the year, not tracked."""
    categories: defaultdict[str, Counter[str]] = defaultdict(Counter)
    display: dict[str, str] = {}
    expenses = g.ledger.options["name_expenses"]
    for txn in g.ledger.all_entries_by_type.Transaction:
        if txn.date.year != year:
            continue
        name = vendor_of(txn)
        display.setdefault(name.casefold(), name)
        for posting in txn.postings:
            if posting.account.startswith(f"{expenses}:"):
                categories[name.casefold()][posting.account] += 1
    out = []
    for key, rows in payments.items():
        nec = sum((p.nec for p in rows), ZERO)
        if key in tracked or not key or nec < 100:
            continue
        cats = categories[key]
        out.append(
            QbPayee(
                name=display.get(key, key),
                nec=nec,
                payments=sum(1 for p in rows if p.nec),
                category=cats.most_common(1)[0][0] if cats else "",
            )
        )
    return sorted(out, key=lambda p: (-p.nec, p.name))


@api_endpoint
def get_qb_contractors(year: int = 0) -> QbContractors:
    """Contractors, their payments and 1099 status for a tax year."""
    ledger = g.ledger
    ledger.changed()
    today = local_today()
    # The 1099 season is about last year until the forms are due.
    year = year or (today.year - 1 if today.month <= 2 else today.year)
    in_year, all_years = _vendor_payments(year)
    filed = {
        (str(c.values[0].value), str(c.values[1].value)): c
        for c in _customs(FILED_TYPE)
        if len(c.values) > 1
    }
    contractors = []
    tracked: set[str] = set()
    for entry in _customs(CONTRACTOR_TYPE):
        name = str(entry.values[0].value)
        fields = _fields(entry, FIELDS)
        names = names_of(name, fields)
        tracked |= names
        payments = sorted(
            (p for n in names for p in in_year.get(n, [])),
            key=lambda p: p.date,
        )
        form = filed.get((name, str(year)))
        contractors.append(
            QbContractor(
                entry_hash=hash_entry(entry),
                name=name,
                start=entry.date,
                fields=fields,
                nec=sum((p.nec for p in payments), ZERO),
                other=sum((p.other for p in payments), ZERO),
                payments=payments,
                total_all_years=sum(
                    (all_years.get(n, ZERO) for n in names), ZERO
                ),
                filed=QbFiled(
                    hash_entry(form), form.date, _fields(form, FILED_FIELDS)
                )
                if form
                else None,
            )
        )
    contractors.sort(key=lambda c: (-c.nec, c.name.casefold()))
    txns = ledger.all_entries_by_type.Transaction
    return QbContractors(
        year=year,
        years=sorted(
            {t.date.year for t in txns} | {year, today.year}, reverse=True
        ),
        today=today,
        threshold=threshold(year),
        currency=(ledger.options["operating_currency"] or ["USD"])[0],
        contractors=contractors,
        payees=_payees(year, tracked, in_year),
    )


# --- Writing -------------------------------------------------------------


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _clean(fields: dict[str, str], allowed: frozenset[str]) -> dict[str, str]:
    unknown = sorted(set(fields) - allowed)
    if unknown:
        msg = f"unknown fields: {', '.join(unknown)}"
        raise ValidationError(msg)
    return {
        key: " ".join(str(value).split())
        for key, value in sorted(fields.items())
        if str(value).strip()
    }


def _date(value: str, what: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        msg = f"{what} looks like 2026-01-31"
        raise ValidationError(msg) from None


def _save(
    kind: str,
    values: list[str],
    day: datetime.date,
    meta: dict[str, str],
    entry_hash: str,
) -> None:
    """Insert a custom entry, or replace `entry_hash` in one write."""
    ledger = g.ledger
    if entry_hash:
        old = next(
            (c for c in _customs(kind) if hash_entry(c) == entry_hash), None
        )
        if old is None:
            msg = "that record isn't in the books (any more)"
            raise ValidationError(msg)
        sha256sum = get_entry_slice(old).sha256sum
        indent = " " * ledger.fava_options.indent
        head = " ".join(f'"{_quote(v)}"' for v in values)
        source = f'{day} custom "{kind}" {head}' + "".join(
            f'\n{indent}{key}: "{_quote(value)}"'
            for key, value in meta.items()
        )
        ledger.file.save_entry_slice(entry_hash, source, sha256sum)
        return
    entry = data.Custom(
        cast("dict[str, object]", meta),
        day,
        kind,
        [ValueType(v, str) for v in values],
    )
    ledger.file.insert_entries([cast("Directive", entry)])


def _delete(kind: str, entry_hash: str) -> None:
    old = next(
        (c for c in _customs(kind) if hash_entry(c) == entry_hash), None
    )
    if old is None:
        msg = "that record isn't in the books (any more)"
        raise ValidationError(msg)
    sha256sum = get_entry_slice(old).sha256sum
    g.ledger.file.delete_entry_slice(entry_hash, sha256sum)


@api_endpoint
def put_qb_contractor(
    name: str, start: str, fields: dict[str, str], entry_hash: str = ""
) -> str:
    """Add a contractor, or update one (`entry_hash`)."""
    g.ledger.changed()
    name = " ".join(name.split())
    if not name:
        msg = "enter the contractor's name"
        raise ValidationError(msg)
    day = _date(start, "the start date")
    meta = _clean(fields, FIELDS)
    if meta.get("entity", "individual") not in ENTITIES:
        msg = f"the entity is one of: {', '.join(sorted(ENTITIES))}"
        raise ValidationError(msg)
    last4 = meta.get("tin_last4", "")
    if last4 and not (len(last4) == 4 and last4.isdigit()):
        msg = "keep only the last 4 digits of the TIN in the books"
        raise ValidationError(msg)
    if "w9_date" in meta:
        _date(meta["w9_date"], "the W-9 date")
    others = [
        c
        for c in _customs(CONTRACTOR_TYPE)
        if hash_entry(c) != entry_hash
        and str(c.values[0].value).casefold() == name.casefold()
    ]
    if others:
        msg = f"{name} is already a contractor"
        raise ValidationError(msg)
    _save(CONTRACTOR_TYPE, [name], day, meta, entry_hash)
    return f"Saved {name}."


@api_endpoint
def delete_qb_contractor(entry_hash: str) -> str:
    """Stop tracking a contractor (payments and files stay)."""
    g.ledger.changed()
    _delete(CONTRACTOR_TYPE, entry_hash)
    return "Removed the contractor; their payments stay in the books."


@api_endpoint
def put_qb_1099_filed(
    name: str,
    year: int,
    date: str,
    fields: dict[str, str],
    entry_hash: str = "",
) -> str:
    """Record (or update) a filed 1099-NEC."""
    g.ledger.changed()
    if not any(
        str(c.values[0].value) == name for c in _customs(CONTRACTOR_TYPE)
    ):
        msg = f"{name} isn't a contractor"
        raise ValidationError(msg)
    if not 2000 <= year <= 2100:
        msg = "the tax year looks like 2026"
        raise ValidationError(msg)
    day = _date(date, "the filing date")
    meta = _clean(fields, FILED_FIELDS)
    if "recipient_sent" in meta:
        _date(meta["recipient_sent"], "the date sent to the contractor")
    _save(FILED_TYPE, [name, str(year)], day, meta, entry_hash)
    return f"Recorded the {year} 1099-NEC for {name}."


@api_endpoint
def delete_qb_1099_filed(entry_hash: str) -> str:
    """Remove a filed-1099 record."""
    g.ledger.changed()
    _delete(FILED_TYPE, entry_hash)
    return "Removed the filing record."

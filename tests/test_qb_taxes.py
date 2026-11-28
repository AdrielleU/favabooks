from __future__ import annotations

import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from typing import TYPE_CHECKING

import pytest

from fava.application import create_app
from fava.qb_taxes import _number

if TYPE_CHECKING:  # pragma: no cover
    from pathlib import Path

    from flask.testing import FlaskClient

LEDGER = """
option "title" "Books"
option "operating_currency" "USD"

2023-01-01 open Assets:Bank:Checking
2025-01-01 open Assets:Bank:Old
2025-02-01 close Assets:Bank:Old
2025-01-01 open Liabilities:Card
2025-01-01 open Income:Services
2025-01-01 open Expenses:Software
2023-01-01 open Expenses:Uncategorized
2025-01-01 open Equity:Owner:Draws:Taxes:Federal
2025-01-01 open Equity:Owner:Draws:Taxes:Utah

2023-01-01 * "IRS" "Too old to suggest"
  Expenses:Uncategorized   1.00 USD
  Assets:Bank:Checking

2025-03-01 * "Client" "Work"
  Assets:Bank:Checking   1000.00 USD
  Income:Services

2025-03-02 ! "SaaS" "Tool"
  Expenses:Software   100.00 USD
  Liabilities:Card

2025-03-03 * "Shop" "Unknown"
  Expenses:Uncategorized   50.00 USD
  Liabilities:Card

2026-01-01 custom "tax-inputs" "2026"
  status: "single"
  wages: "50000"
  bogus: "x"

2026-01-01 custom "other" "x"

2026-01-10 * "Client" "Work"
  Assets:Bank:Checking   2000.00 USD
  Income:Services

2026-02-01 * "IRS" "Old style, no metadata"
  Equity:Owner:Draws:Taxes:Federal   50.00 USD
  Assets:Bank:Checking

2026-03-01 * "Utah" "Another state"
  tax_year: "2025"
  Equity:Owner:Draws:Taxes:Utah   5.00 USD
  Assets:Bank:Checking

2026-04-15 * "IRS" "Q1"
  tax_year: "2026"
  tax_kind: "est-q1"
  tax_task: "fed-est-q1:2026"
  confirmation: "ABC123"
  document: "2026-04-15.irs.pdf"
  Equity:Owner:Draws:Taxes:Federal   300.00 USD
  Assets:Bank:Checking

2026-05-01 * "IRS USATAXPYMT" "Online payment"
  Expenses:Uncategorized   200.00 USD
  Assets:Bank:Checking

2026-05-02 * "AZ DEPT OF REV" "AZTAXES payment"
  Expenses:Uncategorized   100.00 USD
  Assets:Bank:Checking

2026-05-03 * "IRS" "Dismissed"
  tax_payment: "no"
  Expenses:Uncategorized   10.00 USD
  Assets:Bank:Checking

2026-05-04 * "IRS" "Split, not suggested"
  Expenses:Uncategorized   10.00 USD
  Expenses:Software   5.00 USD
  Assets:Bank:Checking
"""


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "books.beancount"
    path.write_text(LEDGER)
    return path


@pytest.fixture
def client(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    today = lambda: datetime.date(2026, 6, 1)  # noqa: E731
    monkeypatch.setattr("fava.qb_taxes.local_today", today)
    app = create_app([ledger], load=True)
    app.testing = True
    return app.test_client()


def call(
    client: FlaskClient, method: str, endpoint: str, **kw: object
) -> tuple[int, Any]:
    url = f"/books/api/{endpoint}"
    if method == "get":
        response = client.get(url, query_string=kw)
    else:
        response = client.put(url, json=kw)
    json = response.get_json()
    return response.status_code, json.get("data", json)


def bad(client: FlaskClient, endpoint: str, **kw: object) -> str:
    status, data = call(client, "put", endpoint, **kw)
    assert status == HTTPStatus.BAD_REQUEST.value, data
    return str(data["detail"])


def test_number() -> None:
    assert _number(None) == Decimal(0)


def test_get(client: FlaskClient) -> None:
    status, data = call(client, "get", "qb_taxes")
    assert status == HTTPStatus.OK.value
    assert data["year"] == 2026
    assert data["years"] == [2026, 2025, 2023]
    assert data["currency"] == "USD"
    assert data["books"] == {
        "income": "2000.00",
        "expenses": "325.00",
        "uncategorized": "320.00",
        "to_review": 0,
    }
    assert data["prior_books"] == {
        "income": "1000.00",
        "expenses": "150.00",
        "uncategorized": "50.00",
        "to_review": 1,
    }
    assert data["inputs"] == {"status": "single", "wages": "50000"}
    assert data["prior_inputs"] == {}
    pays = {p["narration"]: p for p in data["payments"]}
    q1 = pays["Q1"]
    assert q1["jurisdiction"] == "federal"
    assert q1["kind"] == "est-q1"
    assert q1["tax_year"] == 2026
    assert q1["task"] == "fed-est-q1:2026"
    assert q1["amount"] == "300.00"
    assert q1["confirmation"] == "ABC123"
    assert q1["document"] == "2026-04-15.irs.pdf"
    assert q1["guessed"] is False
    old = pays["Old style, no metadata"]
    assert old["guessed"] is True
    assert old["tax_year"] == 2026
    assert old["kind"] == ""
    assert pays["Another state"]["jurisdiction"] == "Utah"
    assert pays["Another state"]["tax_year"] == 2025
    cands = {c["payee"]: c for c in data["candidates"]}
    assert set(cands) == {"IRS USATAXPYMT", "AZ DEPT OF REV"}
    assert cands["IRS USATAXPYMT"]["jurisdiction"] == "federal"
    assert cands["IRS USATAXPYMT"]["amount"] == "200.00"
    assert cands["IRS USATAXPYMT"]["account"] == "Expenses:Uncategorized"
    assert cands["AZ DEPT OF REV"]["jurisdiction"] == "AZ"
    assert data["pay_from"] == [
        "Assets:Bank:Checking",
        "Liabilities:Card",
        "Equity:Owner:Contributions",
    ]

    _, prior = call(client, "get", "qb_taxes", year=2025)
    assert prior["books"]["income"] == "1000.00"
    assert prior["prior_inputs"] == {}


def test_get_without_currency(tmp_path: Path) -> None:
    ledger = tmp_path / "books.beancount"
    ledger.write_text('option "title" "Books"\n')
    app = create_app([ledger], load=True)
    app.testing = True
    data = app.test_client().get("/books/api/qb_taxes").get_json()["data"]
    assert data["currency"] == "USD"
    assert data["payments"] == []
    assert data["pay_from"] == ["Equity:Owner:Contributions"]


def test_record_payment(client: FlaskClient, ledger: Path) -> None:
    good = {
        "date": "2026-06-15",
        "jurisdiction": "AZ",
        "kind": "est-q2",
        "tax_year": 2026,
        "amount": "$1,250.50",
        "paid_from": "Assets:Bank:Checking",
        "confirmation": " AZ  99 ",
    }
    assert "2026-01-31" in bad(
        client, "qb_tax_payment", **{**good, "date": "x"}
    )
    assert "IRS" in bad(
        client, "qb_tax_payment", **{**good, "jurisdiction": "TX"}
    )
    assert "one of" in bad(client, "qb_tax_payment", **{**good, "kind": "q9"})
    assert "looks like 2026" in bad(
        client, "qb_tax_payment", **{**good, "tax_year": 1999}
    )
    assert "above 0" in bad(
        client, "qb_tax_payment", **{**good, "amount": "x"}
    )
    assert "above 0" in bad(
        client, "qb_tax_payment", **{**good, "amount": "0"}
    )
    assert "unknown account" in bad(
        client, "qb_tax_payment", **{**good, "paid_from": "Assets:Nope"}
    )

    status, data = call(client, "put", "qb_tax_payment", **good)
    assert status == HTTPStatus.OK.value, data
    assert len(data["entry_hash"]) > 10
    text = ledger.read_text()
    assert "open Equity:Owner:Draws:Taxes:Arizona" in text
    assert '"Arizona Department of Revenue" "Arizona estimated tax' in text
    assert 'tax_task: "az-est-q2:2026"' in text
    assert 'confirmation: "AZ 99"' in text
    assert "1250.50 USD" in text

    status, data = call(
        client,
        "put",
        "qb_tax_payment",
        **{
            **good,
            "jurisdiction": "federal",
            "kind": "balance",
            "tax_year": 2025,
            "amount": "40",
            "paid_from": "Equity:Owner:Contributions",
            "confirmation": "",
        },
    )
    assert status == HTTPStatus.OK.value, data
    text = ledger.read_text()
    assert "open Equity:Owner:Contributions" in text
    assert '"IRS" "Federal tax balance due, 2025"' in text
    _, taxes = call(client, "get", "qb_taxes")
    balance = next(p for p in taxes["payments"] if p["kind"] == "balance")
    assert balance["task"] == ""
    assert balance["tax_year"] == 2025


def test_classify_and_dismiss(client: FlaskClient, ledger: Path) -> None:
    _, data = call(client, "get", "qb_taxes")
    cands = {c["payee"]: c["entry_hash"] for c in data["candidates"]}
    q1 = next(p for p in data["payments"] if p["narration"] == "Q1")

    assert "isn't in the books" in bad(
        client,
        "qb_tax_classify",
        entry_hash="nope",
        jurisdiction="federal",
        kind="est-q2",
        tax_year=2026,
    )
    assert "doesn't look like" in bad(
        client,
        "qb_tax_classify",
        entry_hash=q1["entry_hash"],
        jurisdiction="federal",
        kind="est-q2",
        tax_year=2026,
    )

    status, msg = call(
        client,
        "put",
        "qb_tax_classify",
        entry_hash=cands["AZ DEPT OF REV"],
        jurisdiction="AZ",
        kind="est-q1",
        tax_year=2026,
    )
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Booked as Arizona estimated tax, 1st quarter, 2026."
    _, data = call(client, "get", "qb_taxes")
    cands = {c["payee"]: c["entry_hash"] for c in data["candidates"]}
    status, msg = call(
        client,
        "put",
        "qb_tax_classify",
        entry_hash=cands["IRS USATAXPYMT"],
        jurisdiction="federal",
        kind="est-q2",
        tax_year=2026,
    )
    assert status == HTTPStatus.OK.value, msg
    text = ledger.read_text()
    assert "open Equity:Owner:Draws:Taxes:Arizona" in text
    assert 'tax_task: "fed-est-q2:2026"' in text
    assert 'tax_task: "az-est-q1:2026"' in text
    _, data = call(client, "get", "qb_taxes")
    assert data["candidates"] == []
    tasks = {p["task"] for p in data["payments"]}
    assert {"fed-est-q2:2026", "az-est-q1:2026"} <= tasks

    split = next(
        p for p in data["payments"] if p["narration"] == "Q1"
    )  # unchanged
    assert split["amount"] == "300.00"


def test_dismiss(client: FlaskClient, ledger: Path) -> None:
    _, data = call(client, "get", "qb_taxes")
    entry_hash = data["candidates"][0]["entry_hash"]
    status, msg = call(client, "put", "qb_tax_dismiss", entry_hash=entry_hash)
    assert status == HTTPStatus.OK.value
    assert msg == "Won't suggest that one again."
    _, data = call(client, "get", "qb_taxes")
    assert len(data["candidates"]) == 1
    assert ledger.read_text().count('tax_payment: "no"') == 2


def test_closed_books(tmp_path: Path) -> None:
    ledger = tmp_path / "books.beancount"
    ledger.write_text(LEDGER + '\n2026-05-31 custom "closed-books" "Closed"\n')
    app = create_app([ledger], load=True)
    app.testing = True
    client = app.test_client()
    _, data = call(client, "get", "qb_taxes", year=2026)
    entry_hash = data["candidates"][0]["entry_hash"]
    assert "closed through 2026-05-31" in bad(
        client, "qb_tax_dismiss", entry_hash=entry_hash
    )


def test_inputs(client: FlaskClient, ledger: Path) -> None:
    assert "unknown inputs: nope" in bad(
        client, "qb_tax_inputs", year=2026, inputs={"nope": "1"}
    )
    assert "looks like 2026" in bad(client, "qb_tax_inputs", year=1, inputs={})
    status, msg = call(
        client,
        "put",
        "qb_tax_inputs",
        year=2026,
        inputs={"status": "mfj", "wages": " 60,000 ", "interest": ""},
    )
    assert status == HTTPStatus.OK.value
    assert msg == "Saved 2 tax inputs for 2026."
    status, _ = call(
        client,
        "put",
        "qb_tax_inputs",
        year=2025,
        inputs={"prior_fed_tax": "1200"},
    )
    assert status == HTTPStatus.OK.value
    text = ledger.read_text()
    assert text.count('custom "tax-inputs" "2026"') == 1
    assert "bogus" not in text
    _, data = call(client, "get", "qb_taxes")
    assert data["inputs"] == {"status": "mfj", "wages": "60,000"}
    assert data["prior_inputs"] == {"prior_fed_tax": "1200"}


def test_inputs_quotes_and_duplicates(tmp_path: Path) -> None:
    ledger = tmp_path / "books.beancount"
    ledger.write_text(
        LEDGER
        + '\n2025-01-01 custom "tax-inputs" "2025"\n  wages: "1"\n'
        + '\n2025-01-01 custom "tax-inputs" "2025"\n  wages: "2"\n'
    )
    app = create_app([ledger], load=True)
    app.testing = True
    client = app.test_client()
    status, _ = call(
        client, "put", "qb_tax_inputs", year=2025, inputs={"wages": "3"}
    )
    assert status == HTTPStatus.OK.value
    assert ledger.read_text().count('custom "tax-inputs" "2025"') == 1
    status, _ = call(
        client,
        "put",
        "qb_tax_inputs",
        year=2026,
        inputs={"status": 'a "b" \\c'},
    )
    assert status == HTTPStatus.OK.value
    _, data = call(client, "get", "qb_taxes", year=2026)
    assert data["inputs"] == {"status": 'a "b" \\c'}
    _, data = call(client, "get", "qb_taxes", year=2025)
    assert data["inputs"] == {"wages": "3"}

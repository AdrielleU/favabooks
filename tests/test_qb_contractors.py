from __future__ import annotations

import datetime
from http import HTTPStatus
from typing import Any
from typing import TYPE_CHECKING

import pytest

from fava.application import create_app

if TYPE_CHECKING:  # pragma: no cover
    from pathlib import Path

    from flask.testing import FlaskClient

LEDGER = """
option "title" "Books"
option "operating_currency" "USD"

2024-01-01 open Assets:Bank:Checking
2025-01-01 open Liabilities:Card
2025-01-01 open Liabilities:AccountsPayable
2025-01-01 open Income:Services
2024-01-01 open Expenses:Contract-Labor
2025-01-01 open Expenses:Software

2025-01-10 custom "contractor" "Jo Smith"
  business_name: "Smith IT LLC"
  aliases: "ZELLE JO SMITH; J Smith"
  tin_last4: "1234"
  bogus: "dropped"

2025-03-01 custom "contractor" "Corp Co"
  entity: "c-corp"

2026-01-20 custom "1099-filed" "Jo Smith" "2025"
  amount: "1600.00"
  method: "IRIS"

2026-01-21 custom "1099-filed" "Half"

2026-01-01 custom "other" "x"

2024-12-01 * "Jo Smith" "Last year"
  Expenses:Contract-Labor   100.00 USD
  Assets:Bank:Checking

2025-02-01 * "Smith IT LLC" "February"
  Expenses:Contract-Labor   1000.00 USD
  Assets:Bank:Checking

2025-03-01 * "ZELLE JO SMITH" "March"
  Expenses:Contract-Labor   500.00 USD
  Assets:Bank:Checking

2025-04-01 * "J Smith" "By card"
  Expenses:Contract-Labor   200.00 USD
  Liabilities:Card

2025-09-01 * "Bill payment" "Pay Jo's bill"
  vendor: "Jo Smith"
  Liabilities:AccountsPayable   100.00 USD
  Assets:Bank:Checking

2025-05-01 * "Vendor X" "Big"
  Expenses:Contract-Labor   300.00 USD
  Assets:Bank:Checking

2025-05-02 * "Tiny" "Small"
  Expenses:Software   50.00 USD
  Assets:Bank:Checking

2025-06-01 * "Client" "Sale with a fee"
  Assets:Bank:Checking   970.00 USD
  Expenses:Software   30.00 USD
  Income:Services   -1000.00 USD

2025-07-01 * "No payee"
  Expenses:Software   150.00 USD
  Assets:Bank:Checking

2025-08-01 * "Card company" "Pay the card"
  Liabilities:Card   200.00 USD
  Assets:Bank:Checking

2025-10-01 * "Payable Only" "Bill paid"
  Liabilities:AccountsPayable   150.00 USD
  Assets:Bank:Checking
"""


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    path = tmp_path / "books.beancount"
    path.write_text(LEDGER)
    return path


def make_client(
    ledger: Path, monkeypatch: pytest.MonkeyPatch, today: datetime.date
) -> FlaskClient:
    monkeypatch.setattr("fava.qb_contractors.local_today", lambda: today)
    app = create_app([ledger], load=True)
    app.testing = True
    return app.test_client()


@pytest.fixture
def client(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    return make_client(ledger, monkeypatch, datetime.date(2026, 2, 10))


def call(
    client: FlaskClient, method: str, endpoint: str, **kw: object
) -> tuple[int, Any]:
    url = f"/books/api/{endpoint}"
    if method == "get":
        response = client.get(url, query_string=kw)
    elif method == "delete":
        response = client.delete(url, query_string=kw)
    else:
        response = client.put(url, json=kw)
    json_ = response.get_json()
    return response.status_code, json_.get("data", json_)


def bad(client: FlaskClient, method: str, endpoint: str, **kw: object) -> str:
    status, data = call(client, method, endpoint, **kw)
    assert status == HTTPStatus.BAD_REQUEST.value, data
    return str(data["detail"])


def test_get(client: FlaskClient) -> None:
    status, data = call(client, "get", "qb_contractors")
    assert status == HTTPStatus.OK.value
    # In February, the 1099 season is about last year.
    assert data["year"] == 2025
    assert data["threshold"] == "600"
    assert data["years"] == [2026, 2025, 2024]
    assert data["currency"] == "USD"
    jo, corp = data["contractors"]
    assert jo["name"] == "Jo Smith"
    assert jo["start"] == "2025-01-10"
    assert jo["fields"] == {
        "business_name": "Smith IT LLC",
        "aliases": "ZELLE JO SMITH; J Smith",
        "tin_last4": "1234",
    }
    assert jo["nec"] == "1600.00"
    assert jo["other"] == "200.00"
    assert [(p["date"], p["nec"], p["other"]) for p in jo["payments"]] == [
        ("2025-02-01", "1000.00", "0"),
        ("2025-03-01", "500.00", "0"),
        ("2025-04-01", "0", "200.00"),
        ("2025-09-01", "100.00", "0"),
    ]
    assert jo["total_all_years"] == "1900.00"
    assert jo["filed"]["fields"] == {"amount": "1600.00", "method": "IRIS"}
    assert jo["filed"]["date"] == "2026-01-20"
    assert corp["nec"] == "0"
    assert corp["filed"] is None
    assert corp["fields"] == {"entity": "c-corp"}
    assert data["payees"] == [
        {
            "name": "Vendor X",
            "nec": "300.00",
            "payments": 1,
            "category": "Expenses:Contract-Labor",
        },
        {
            "name": "Payable Only",
            "nec": "150.00",
            "payments": 1,
            "category": "",
        },
    ]


def test_get_in_season(ledger: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = make_client(ledger, monkeypatch, datetime.date(2026, 6, 1))
    _, data = call(client, "get", "qb_contractors")
    assert data["year"] == 2026
    assert data["threshold"] == "2000"
    _, data = call(client, "get", "qb_contractors", year=2024)
    assert data["contractors"][0]["nec"] == "100.00"


def test_contractor(client: FlaskClient, ledger: Path) -> None:
    good = {
        "name": "  Ana   Diaz ",
        "start": "2025-06-01",
        "fields": {
            "entity": "llc-single",
            "tin_type": "EIN",
            "tin_last4": "9876",
            "w9_date": "2025-06-02",
            "w9": "w9/2025/ana.pdf",
            "note": 'says "hi"',
            "email": "",
        },
    }

    def put(**kw: object) -> str:
        return bad(client, "put", "qb_contractor", **{**good, **kw})

    assert "contractor's name" in put(name=" ")
    assert "start date" in put(start="June")
    assert "unknown fields: nope" in put(fields={"nope": "1"})
    assert "entity is one of" in put(fields={"entity": "robot"})
    assert "foreign" in bad(
        client, "put", "qb_contractor", **{**good, "fields": {"entity": "x"}}
    )
    assert "last 4 digits" in put(fields={"tin_last4": "123-45-6789"})
    assert "last 4 digits" in put(fields={"tin_last4": "12a4"})
    assert "W-9 date" in put(fields={"w9_date": "soon"})
    assert "already a contractor" in put(name="jo smith")

    status, msg = call(client, "put", "qb_contractor", **good)
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Saved Ana Diaz."
    text = ledger.read_text()
    assert '2025-06-01 custom "contractor" "Ana Diaz"' in text
    assert 'tin_last4: "9876"' in text
    assert "email" not in text

    _, data = call(client, "get", "qb_contractors")
    ana = next(c for c in data["contractors"] if c["name"] == "Ana Diaz")
    assert ana["fields"]["note"] == 'says "hi"'
    assert "isn't in the books" in put(name="Someone", entry_hash="nope")
    status, msg = call(
        client,
        "put",
        "qb_contractor",
        name="Ana Diaz",
        start="2025-06-05",
        fields={"status": "ended"},
        entry_hash=ana["entry_hash"],
    )
    assert status == HTTPStatus.OK.value, msg
    text = ledger.read_text()
    assert '2025-06-05 custom "contractor" "Ana Diaz"\n  status: "ended"' in (
        text
    )
    assert "9876" not in text

    _, data = call(client, "get", "qb_contractors")
    ana = next(c for c in data["contractors"] if c["name"] == "Ana Diaz")
    status, msg = call(
        client, "delete", "qb_contractor", entry_hash=ana["entry_hash"]
    )
    assert status == HTTPStatus.OK.value
    assert "payments stay" in msg
    assert "Ana Diaz" not in ledger.read_text()
    assert "isn't in the books" in bad(
        client, "delete", "qb_contractor", entry_hash=ana["entry_hash"]
    )


def test_filed(client: FlaskClient, ledger: Path) -> None:
    good = {
        "name": "Corp Co",
        "year": 2025,
        "date": "2026-01-25",
        "fields": {"amount": "700.00", "recipient_sent": "2026-01-25"},
    }

    def put(**kw: object) -> str:
        return bad(client, "put", "qb_1099_filed", **{**good, **kw})

    assert "isn't a contractor" in put(name="Nobody")
    assert "looks like 2026" in put(year=1999)
    assert "filing date" in put(date="x")
    assert "sent to the contractor" in put(fields={"recipient_sent": "x"})
    assert "unknown fields" in put(fields={"tin": "123456789"})

    status, msg = call(client, "put", "qb_1099_filed", **good)
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Recorded the 2025 1099-NEC for Corp Co."
    assert '2026-01-25 custom "1099-filed" "Corp Co" "2025"' in (
        ledger.read_text()
    )

    _, data = call(client, "get", "qb_contractors")
    corp = next(c for c in data["contractors"] if c["name"] == "Corp Co")
    filed = corp["filed"]
    status, _ = call(
        client,
        "put",
        "qb_1099_filed",
        **{**good, "fields": {"amount": "710.00"}},
        entry_hash=filed["entry_hash"],
    )
    assert status == HTTPStatus.OK.value
    text = ledger.read_text()
    assert 'amount: "710.00"' in text
    assert "700.00" not in text

    _, data = call(client, "get", "qb_contractors")
    corp = next(c for c in data["contractors"] if c["name"] == "Corp Co")
    status, msg = call(
        client,
        "delete",
        "qb_1099_filed",
        entry_hash=corp["filed"]["entry_hash"],
    )
    assert status == HTTPStatus.OK.value
    assert msg == "Removed the filing record."
    assert "isn't in the books" in bad(
        client,
        "delete",
        "qb_1099_filed",
        entry_hash=corp["filed"]["entry_hash"],
    )

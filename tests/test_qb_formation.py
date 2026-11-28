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

2025-01-01 open Liabilities:Card
2025-01-01 open Expenses:Legal:Startup
2025-01-01 open Expenses:Legal
2025-01-01 open Expenses:Software
2025-01-01 open Expenses:LegalFake

2025-01-03 * "ZenBusiness" "Operating Agreement + AZ Jurisdiction Fees"
  document: "2025-01-03.zenbusiness.pdf"
  Expenses:Legal:Startup   184.00 USD
  Liabilities:Card

2025-01-13 * "ZenBusiness" "EIN bundle + Registered Agent Service"
  service_period: "2025-01-13 to 2026-01-13"
  Expenses:Legal:Startup   348.00 USD
  Liabilities:Card

2025-02-01 * "Arizona Statutory Agent" "Statutory agent service"
  service_period: "2025-02-01 to 2025-12-31"
  Expenses:Software   49.00 USD
  Liabilities:Card

2025-03-01 * "LegalZoom" "Trademark search"
  service_period: "not a period"
  Expenses:Software   20.00 USD
  Liabilities:Card

2025-03-02 * "Attorney" "Contract review"
  service_period: "2025-02-30 to 2025-02-31"
  Expenses:Legal   300.00 USD
  Liabilities:Card

2025-04-01 * "SaaS" "Not legal"
  Expenses:Software    10.00 USD
  Expenses:LegalFake    5.00 USD
  Liabilities:Card

2025-05-02 custom "other" "x"

2025-05-01 * "ZenBusiness" "Refund to card only"
  Liabilities:Card   10.00 USD
  Liabilities:Card  -10.00 USD
"""


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FlaskClient:
    today = lambda: datetime.date(2025, 6, 1)  # noqa: E731
    monkeypatch.setattr("fava.qb_formation.local_today", today)
    ledger = tmp_path / "books.beancount"
    ledger.write_text(LEDGER)
    app = create_app([ledger], load=True)
    app.testing = True
    return app.test_client()


def test_formation(client: FlaskClient) -> None:
    response = client.get("/books/api/qb_formation")
    assert response.status_code == HTTPStatus.OK.value
    data = response.get_json()["data"]
    assert data["today"] == "2025-06-01"
    rows = data["rows"]
    assert [(r["payee"], r["amount"]) for r in rows] == [
        ("ZenBusiness", "184.00"),
        ("ZenBusiness", "348.00"),
        ("Arizona Statutory Agent", "49.00"),
        ("LegalZoom", "20.00"),
        ("Attorney", "300.00"),
    ]
    first, second, agent, zoom, attorney = rows
    assert first["document"] == "2025-01-03.zenbusiness.pdf"
    assert first["account"] == "Expenses:Legal:Startup"
    assert first["agent"] is False
    assert first["paid_through"] is None
    assert second["agent"] is True
    assert second["paid_through"] == "2026-01-13"
    assert agent["agent"] is True
    assert agent["account"] == "Expenses:Software"
    assert zoom["paid_through"] is None
    assert attorney["paid_through"] is None
    assert attorney["account"] == "Expenses:Legal"
    assert data["agent_paid_through"] == "2026-01-13"
    assert data["done"] == []


def test_formation_empty(tmp_path: Path) -> None:
    ledger = tmp_path / "books.beancount"
    ledger.write_text('option "title" "Books"\n')
    app = create_app([ledger], load=True)
    app.testing = True
    data = app.test_client().get("/books/api/qb_formation").get_json()["data"]
    assert data["rows"] == []
    assert data["agent_paid_through"] is None


def test_task_done(client: FlaskClient, tmp_path: Path) -> None:
    def call(method: str, endpoint: str, **kw: str) -> tuple[int, Any]:
        url = f"/books/api/{endpoint}"
        if method == "delete":
            response = client.delete(url, query_string=kw)
        else:
            response = client.put(url, json=kw)
        json = response.get_json()
        return response.status_code, json.get("data", json)

    def bad(**kw: str) -> str:
        body = {"task": "fed-1040:2025", "date": "2026-04-10", **kw}
        status, data = call("put", "qb_task_done", **body)
        assert status == HTTPStatus.BAD_REQUEST.value, data
        return str(data["detail"])

    assert "checklist item" in bad(task="Bad Id!")
    assert "2026-01-31" in bad(date="April")

    status, msg = call(
        "put", "qb_task_done", task="fed-1040:2025", date="2026-04-10"
    )
    assert status == HTTPStatus.OK.value
    assert msg == "Marked done on 2026-04-10."
    status, _ = call(
        "put",
        "qb_task_done",
        task="az-140:2025",
        date="2026-04-11",
        note="  filed   online ",
    )
    assert status == HTTPStatus.OK.value
    assert "already marked done" in bad()
    text = (tmp_path / "books.beancount").read_text()
    assert '2026-04-10 custom "tax-done" "fed-1040:2025"' in text
    assert '"az-140:2025" "filed online"' in text

    data = client.get("/books/api/qb_formation").get_json()["data"]
    done = {d["task"]: d for d in data["done"]}
    assert done["fed-1040:2025"]["note"] == ""
    assert done["fed-1040:2025"]["date"] == "2026-04-10"
    assert done["az-140:2025"]["note"] == "filed online"

    entry_hash = done["fed-1040:2025"]["entry_hash"]
    status, msg = call("delete", "qb_task_done", entry_hash=entry_hash)
    assert status == HTTPStatus.OK.value
    assert msg == "Marked not done."
    status, data = call("delete", "qb_task_done", entry_hash=entry_hash)
    assert status == HTTPStatus.BAD_REQUEST.value
    assert "isn't in the books" in str(data["detail"])
    assert "fed-1040:2025" not in (tmp_path / "books.beancount").read_text()

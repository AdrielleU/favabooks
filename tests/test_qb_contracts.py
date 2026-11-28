from __future__ import annotations

import datetime
import hashlib
import io
import json
from http import HTTPStatus
from typing import Any
from typing import TYPE_CHECKING

import pytest

from fava.application import create_app

if TYPE_CHECKING:  # pragma: no cover
    from pathlib import Path

    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

ACME = b"%PDF-1.4 acme signed"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write(path: Path, data: bytes | str = b"%PDF-1.4") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data)
    else:
        path.write_bytes(data)


MANIFEST = {
    "templates": [
        {
            "id": "SV-MNDA",
            "title": "Mutual Non-Disclosure Agreement",
            "version": "1.0",
            "line_of_business": "services",
            "standard": "Common Paper Mutual NDA 1.0",
            "signers": [
                {"party": "us", "role": "PARTY 1"},
                {"party": "counterparty", "role": "PARTY 2"},
                "junk",
            ],
            "pdf": {
                "llc": {"path": "dist/llc/nda.pdf", "sha256": "abc"},
                "dba": {"path": "dist/dba/nda.pdf"},
                "bad": "x",
                "nopath": {"sha256": "x"},
                "escape": {"path": "../../escape.pdf"},
            },
        },
        {
            "id": "SW-CSA",
            "pdf": "not a dict",
            "signers": "x",
            "standard": None,
        },
        {"title": "no id"},
        "junk",
    ]
}

LEDGER = f"""
option "title" "Books"

2026-01-05 custom "contract" "signed/2026/acme.pdf"
  counterparty: "Acme Dental"
  template: "SV-MNDA"
  expires: "2027-01-05"
  sha256: "{sha(ACME)}"
  bogus: "dropped"

2026-02-01 custom "contract" "signed/2026/beta.pdf"
  counterparty: "Beta"
  sha256: "0000"

2026-03-01 custom "contract" "signed/missing.pdf"
  counterparty: "Gone"

2026-03-02 custom "contract" "../outside.pdf"
  counterparty: "Outside"

2026-01-01 custom "other" "x"
"""


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    legal = tmp_path / "legal"
    write(legal / "templates/dist/manifest.json", json.dumps(MANIFEST))
    write(legal / "templates/dist/llc/nda.pdf")
    write(legal / "templates/dist/other.pdf")
    write(legal / "templates/commonpaper/terms.pdf")
    write(legal / "templates/extra/Our-Consulting_Agreement.pdf")
    write(legal / "templates/top.pdf")
    write(legal / "templates/notes.md", "# notes")
    write(legal / "templates/.hidden/secret.pdf")
    write(legal / "signed/2026/acme.pdf", ACME)
    write(legal / "signed/2026/beta.pdf", b"%PDF changed")
    write(legal / "signed/2026/new.pdf")
    write(legal / "signed/notes.txt", "hello")
    write(legal / "signed/README.md", "# how to")
    write(legal / "signed/2026/ledger.beancount", "x")
    write(tmp_path / "escape.pdf")
    path = tmp_path / "books.beancount"
    path.write_text(LEDGER)
    return path


@pytest.fixture
def client(ledger: Path) -> FlaskClient:
    app = create_app([ledger], load=True)
    app.testing = True
    return app.test_client()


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
    status, data = call(client, "get", "qb_contracts")
    assert status == HTTPStatus.OK.value
    assert data["folder"] == "legal"
    assert data["exists"] is True
    templates = {t["id"]: t for t in data["templates"]}
    nda = templates["SV-MNDA"]
    assert nda["group"] == "services"
    assert nda["signers"] == ["PARTY 1 (us)", "PARTY 2"]
    assert nda["files"] == [
        {
            "variant": "llc",
            "path": "templates/dist/llc/nda.pdf",
            "sha256": "abc",
            "exists": True,
        },
        {
            "variant": "dba",
            "path": "templates/dist/dba/nda.pdf",
            "sha256": "",
            "exists": False,
        },
    ]
    assert templates["SW-CSA"]["files"] == []
    assert templates["SW-CSA"]["title"] == "SW-CSA"
    assert templates["SW-CSA"]["signers"] == []
    assert templates["SW-CSA"]["standard"] == ""
    extra = templates["Our-Consulting_Agreement"]
    assert extra["title"] == "Our Consulting Agreement"
    assert extra["group"] == "extra"
    assert extra["files"][0]["path"] == (
        "templates/extra/Our-Consulting_Agreement.pdf"
    )
    assert templates["top"]["group"] == ""
    assert set(templates) == {
        "SV-MNDA",
        "SW-CSA",
        "Our-Consulting_Agreement",
        "top",
    }

    assert [f["path"] for f in data["unrecorded"]] == [
        "signed/2026/new.pdf",
        "signed/notes.txt",
    ]
    assert data["unrecorded"][1]["size"] == 5
    contracts = {c["fields"]["counterparty"]: c for c in data["contracts"]}
    acme = contracts["Acme Dental"]
    assert acme["fields"] == {
        "counterparty": "Acme Dental",
        "template": "SV-MNDA",
        "expires": "2027-01-05",
    }
    assert acme["exists"] is True
    assert acme["changed"] is False
    assert contracts["Beta"]["changed"] is True
    assert contracts["Gone"]["exists"] is False
    assert contracts["Gone"]["changed"] is False
    assert contracts["Outside"]["exists"] is False
    assert data["contracts"][0]["date"] == "2026-03-02"


def test_folder_setting(tmp_path: Path) -> None:
    ledger = tmp_path / "books.beancount"
    write(tmp_path / "papers/templates/dist/manifest.json", "not json")
    ledger.write_text(
        'option "title" "Books"\n2026-01-01 custom "legal-folder" "papers"\n'
    )
    app = create_app([ledger], load=True)
    app.testing = True
    _, data = call(app.test_client(), "get", "qb_contracts")
    assert data["folder"] == "papers"
    assert data["exists"] is True
    assert data["templates"] == []
    assert data["unrecorded"] == []

    elsewhere = tmp_path / "elsewhere"
    ledger.write_text(f'2026-01-01 custom "legal-folder" "{elsewhere}"\n')
    write(
        tmp_path / "sub/books.beancount",
        f'option "title" "Books"\ninclude "{ledger}"\n',
    )
    app = create_app([tmp_path / "sub/books.beancount"], load=True)
    app.testing = True
    _, data = call(app.test_client(), "get", "qb_contracts")
    assert data["folder"] == str(elsewhere)
    assert data["exists"] is False


def test_manifest_not_a_dict(tmp_path: Path) -> None:
    write(tmp_path / "legal/templates/dist/manifest.json", "[1]")
    ledger = tmp_path / "books.beancount"
    ledger.write_text('option "title" "Books"\n')
    app = create_app([ledger], load=True)
    app.testing = True
    _, data = call(app.test_client(), "get", "qb_contracts")
    assert data["templates"] == []


def test_file_route(client: FlaskClient) -> None:
    ok = client.get("/books/qb_legal_file/?path=signed/2026/acme.pdf")
    assert ok.status_code == HTTPStatus.OK.value
    assert ok.data == ACME
    for path in [
        "",
        "../books.beancount",
        "../escape.pdf",
        "signed",
        "signed/2026/ledger.beancount",
        "signed/none.pdf",
    ]:
        response = client.get(f"/books/qb_legal_file/?path={path}")
        assert response.status_code == HTTPStatus.NOT_FOUND.value, path


def test_record(client: FlaskClient, ledger: Path) -> None:
    good = {
        "path": "signed/2026/new.pdf",
        "date": "2026-04-01",
        "fields": {
            "counterparty": "  New  Co ",
            "template": "SV-MNDA",
            "expires": "2027-04-01",
            "notice_days": "30",
            "note": 'says "hi"',
            "envelope": "",
        },
    }

    def put(**kw: object) -> str:
        return bad(client, "put", "qb_contract", **{**good, **kw})

    assert "isn't in the legal folder" in put(path="../escape.pdf")
    assert "isn't in the legal folder" in put(path="signed/none.pdf")
    assert "isn't in the legal folder" in put(path="signed")
    assert "signed date" in put(date="April")
    assert "unknown fields: nope" in put(fields={"nope": "x"})
    assert "who the contract is with" in put(fields={"counterparty": " "})
    assert "expires looks like" in put(
        fields={"counterparty": "x", "expires": "soon"}
    )
    assert "whole number" in put(
        fields={"counterparty": "x", "notice_days": "30d"}
    )
    assert "already recorded" in put(path="signed/2026/acme.pdf")

    status, msg = call(client, "put", "qb_contract", **good)
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Recorded new.pdf."
    text = ledger.read_text()
    assert '2026-04-01 custom "contract" "signed/2026/new.pdf"' in text
    assert 'counterparty: "New Co"' in text
    assert f'sha256: "{sha(b"%PDF-1.4")}"' in text
    assert "envelope" not in text

    _, data = call(client, "get", "qb_contracts")
    new = next(
        c for c in data["contracts"] if c["path"] == "signed/2026/new.pdf"
    )
    assert new["fields"]["note"] == 'says "hi"'
    assert data["unrecorded"] == [
        {
            "path": "signed/notes.txt",
            "name": "notes.txt",
            "size": 5,
            "modified": data["unrecorded"][0]["modified"],
        }
    ]

    assert "isn't in the books" in put(entry_hash="nope")
    status, msg = call(
        client,
        "put",
        "qb_contract",
        **{
            **good,
            "date": "2026-04-02",
            "fields": {"counterparty": "New Co", "status": "ended"},
            "entry_hash": new["entry_hash"],
        },
    )
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Updated the record for new.pdf."
    text = ledger.read_text()
    assert '2026-04-02 custom "contract" "signed/2026/new.pdf"' in text
    assert 'status: "ended"' in text
    assert "2027-04-01" not in text

    _, data = call(client, "get", "qb_contracts")
    new = next(
        c for c in data["contracts"] if c["path"] == "signed/2026/new.pdf"
    )
    status, msg = call(
        client, "delete", "qb_contract", entry_hash=new["entry_hash"]
    )
    assert status == HTTPStatus.OK.value
    assert "file is still" in msg
    assert "signed/2026/new.pdf" not in ledger.read_text()
    assert "isn't in the books" in bad(
        client, "delete", "qb_contract", entry_hash=new["entry_hash"]
    )


def test_upload(client: FlaskClient, ledger: Path) -> None:
    year = str(datetime.date.today().year)  # noqa: DTZ011

    def upload(name: str) -> TestResponse:
        return client.put(
            "/books/api/qb_contract_upload",
            data={"file": (io.BytesIO(b"%PDF signed"), name)},
            content_type="multipart/form-data",
        )

    response = upload("Acme MNDA - signed.pdf")
    assert response.status_code == HTTPStatus.OK.value
    assert (
        response.get_json()["data"] == f"signed/{year}/Acme MNDA - signed.pdf"
    )
    saved = ledger.parent / "legal/signed" / year / "Acme MNDA - signed.pdf"
    assert saved.read_bytes() == b"%PDF signed"

    again = upload("Acme MNDA - signed.pdf")
    assert again.status_code == HTTPStatus.BAD_REQUEST.value
    assert "already exists" in again.get_json()["detail"]
    for name in ["evil.exe", ".hidden.pdf"]:
        response = upload(name)
        assert response.status_code == HTTPStatus.BAD_REQUEST.value, name
    w9 = client.put(
        "/books/api/qb_contract_upload",
        data={"file": (io.BytesIO(b"%PDF w9"), "Jo W-9.pdf"), "folder": "w9"},
        content_type="multipart/form-data",
    )
    assert w9.get_json()["data"] == f"w9/{year}/Jo W-9.pdf"
    form = client.put(
        "/books/api/qb_contract_upload",
        data={
            "file": (io.BytesIO(b"%PDF w2"), "W-2.pdf"),
            "folder": "tax-forms",
            "year": "2025",
        },
        content_type="multipart/form-data",
    )
    assert form.get_json()["data"] == "tax-forms/2025/W-2.pdf"
    nowhere = client.put(
        "/books/api/qb_contract_upload",
        data={"file": (io.BytesIO(b"x"), "x.pdf"), "folder": "../x"},
        content_type="multipart/form-data",
    )
    assert nowhere.status_code == HTTPStatus.BAD_REQUEST.value
    sneaky = upload("../../sneaky.pdf")
    assert sneaky.status_code == HTTPStatus.OK.value
    assert sneaky.get_json()["data"] == f"signed/{year}/sneaky.pdf"

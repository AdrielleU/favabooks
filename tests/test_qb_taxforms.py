from __future__ import annotations

import subprocess
from http import HTTPStatus
from typing import Any
from typing import TYPE_CHECKING

import pytest

from fava import qb_taxforms
from fava.application import create_app
from fava.qb_taxforms import detect_form
from fava.qb_taxforms import FORMS
from fava.qb_taxforms import parse_boxes
from fava.qb_taxforms import payer_of
from fava.qb_taxforms import read_text
from fava.qb_taxforms import tax_year_of

if TYPE_CHECKING:  # pragma: no cover
    from collections.abc import Sequence
    from pathlib import Path

    from flask.testing import FlaskClient


def make_pdf(lines: Sequence[str]) -> bytes:
    """A one-page PDF with the given lines of text (or none)."""

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    body = "".join(f"({esc(line)}) Tj 0 -16 Td " for line in lines)
    stream = f"BT /F1 11 Tf 50 750 Td {body}ET".encode() if lines else b""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
        ),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    return out + b"startxref\n%d\n%%%%EOF\n" % xref


W2_COLUMNS = """
Form W-2 Wage and Tax Statement 2025
Employer's name: Acme Widgets Inc
1 Wages, tips, other compensation 2 Federal income tax withheld
52,300.00 6,120.50
3 Social security wages 4 Social security tax withheld
55,000.00 3,410.00
5 Medicare wages and tips 6 Medicare tax withheld
55,000.00 797.50
16 State wages, tips, etc. 17 State income tax
52,300.00 1,307.50
"""

W2_SIMPLE = """SAMPLE DOCUMENT - FICTIONAL, FOR TESTING ONLY
Form W-2 [sample]
Employer: Acme Widgets Inc
Box 1: $62000.00  Box 2: $6200.00
"""


def test_detect() -> None:
    samples = {
        "Consolidated 1099 Example Brokerage": "1099 (brokerage)",
        "Form W-2 Wage and Tax Statement": "W-2",
        "Form 1099-NEC Nonemployee compensation": "1099-NEC",
        "Form 1099-K Payment Card and Third Party": "1099-K",
        "Form 1099-MISC": "1099-MISC",
        "Form 1099-G Certain Government Payments": "1099-G",
        "Form 1099-INT Interest Income": "1099-INT",
        "Form 1099-DIV Dividends and Distributions": "1099-DIV",
        "Form 1098-E Student Loan Interest Statement": "1098-E",
        "Form 1098 Mortgage Interest Statement": "1098",
        "A receipt for coffee": "",
    }
    for text, form in samples.items():
        assert detect_form(text) == form, text


def test_parse_w2() -> None:
    assert parse_boxes(W2_COLUMNS, "W-2") == {
        "wages": "52300.00",
        "fed_withheld": "6120.50",
        "ss_wages": "55000.00",
        "medicare_wages": "55000.00",
        "state_wages": "52300.00",
        "state_withheld": "1307.50",
    }
    assert parse_boxes(W2_SIMPLE, "W-2") == {
        "wages": "62000.00",
        "fed_withheld": "6200.00",
    }
    assert payer_of(W2_COLUMNS) == "Acme Widgets Inc"
    assert payer_of(W2_SIMPLE) == "Acme Widgets Inc"
    assert tax_year_of(W2_COLUMNS) == 2025


def test_parse_other_forms() -> None:
    assert parse_boxes(
        "Form 1099-INT\nPayer: Sample Bank\nBox 1 Interest: $42.00\n"
        "Tax year 2025",
        "1099-INT",
    ) == {"interest": "42.00"}
    assert parse_boxes(
        "1099-DIV\n1a Total ordinary dividends\n$340.00\n"
        "1b Qualified dividends $120.00\n"
        "2a Total capital gain distr. 15.25\n"
        "4 Federal income tax withheld (0.00)",
        "1099-DIV",
    ) == {
        "ord_div": "340.00",
        "qual_div": "120.00",
        "lt_gain": "15.25",
        "fed_withheld": "-0.00",
    }
    assert parse_boxes(
        "Consolidated 1099\nInterest $125.00, Ordinary div $340.00",
        "1099 (brokerage)",
    ) == {"interest": "125.00", "ord_div": "340.00"}
    assert parse_boxes(
        "Form 1099-NEC\nBox 1 Nonemployee comp: $4500.00", "1099-NEC"
    ) == {"nec_income": "4500.00"}
    assert parse_boxes(
        "1099-K\n1a Gross amount of payment card/third party network "
        "transactions 12,345.67",
        "1099-K",
    ) == {"k_gross": "12345.67"}
    assert parse_boxes("1099-MISC\n3 Other income 600.00", "1099-MISC") == {
        "other_income": "600.00"
    }
    assert parse_boxes(
        "1099-G\n1 Unemployment compensation\n4,200.00", "1099-G"
    ) == {"other_income": "4200.00"}
    assert parse_boxes(
        "Form 1098-E\nStudent loan interest received: $850.00", "1098-E"
    ) == {"student_loan_interest": "850.00"}
    assert parse_boxes(
        "1098\n1 Mortgage interest received from payer(s)/borrower(s) "
        "8,100.00",
        "1098",
    ) == {"mortgage_interest": "8100.00"}
    # A label with no amount near it, and an unknown form.
    assert parse_boxes("1099-INT\nInterest income\n\n\nn/a", "1099-INT") == {}
    assert parse_boxes("anything 12.00", "") == {}
    # Two labels whose next row doesn't have two amounts: read one by one.
    assert parse_boxes(
        "1 Wages, tips, other compensation 2 Federal income tax withheld\n"
        "52,300.00\n",
        "W-2",
    ) == {"wages": "52300.00", "fed_withheld": "52300.00"}


def test_years_and_payers() -> None:
    assert tax_year_of("For calendar year 2024") == 2024
    assert tax_year_of("2023 then 2025 and 2025") == 2025
    assert tax_year_of("no year") is None
    assert payer_of("PAYER'S name: Sample Bank, N.A.") == "Sample Bank"
    assert payer_of("Employer\u2019s name: Acme") == "Acme"
    assert payer_of("nothing") == ""
    assert set(FORMS) >= {"W-2", "1099-NEC", "1099-INT", "1098-E"}


def test_read_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    text_pdf = tmp_path / "w2.pdf"
    text_pdf.write_bytes(make_pdf(W2_COLUMNS.strip().splitlines()))
    text, method = read_text(text_pdf)
    assert method == "text"
    assert "Wage and Tax Statement" in text

    scan = tmp_path / "scan.pdf"
    scan.write_bytes(make_pdf([]))
    photo = tmp_path / "photo.png"
    photo.write_bytes(b"not really a png")

    monkeypatch.setattr("shutil.which", lambda _: None)
    assert read_text(scan) == ("", "none")
    assert qb_taxforms.ocr_available() is False

    calls: list[list[str]] = []

    def fake_run(
        args: list[str], **_kw: object
    ) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stdout="Form W-2 OCR\n")

    monkeypatch.setattr("shutil.which", lambda _: "/bin/tesseract")
    monkeypatch.setattr("subprocess.run", fake_run)
    assert qb_taxforms.ocr_available() is True
    assert read_text(scan) == ("Form W-2 OCR\n", "ocr")
    assert calls[0][0] == "/bin/tesseract"
    assert calls[0][1].endswith("page0.pgm")
    assert read_text(photo) == ("Form W-2 OCR\n", "ocr")
    assert calls[1][1] == str(photo)


LEDGER = """
option "title" "Books"

2026-02-01 custom "tax-form" "tax-forms/2025/w2.pdf"
  form: "W-2"
  payer: "Acme"
  tax_year: "2025"
  wages: "52300.00"
  bogus: "x"

2026-02-02 custom "tax-form" ""
  form: "1099-INT"
  tax_year: "2024"
  interest: "10.00"

2026-02-03 custom "tax-form" "x.pdf"
  form: "W-2"
  tax_year: "soon"

2026-02-04 custom "other" "x"
"""


@pytest.fixture
def ledger(tmp_path: Path) -> Path:
    legal = tmp_path / "legal/tax-forms/2025"
    legal.mkdir(parents=True)
    (legal / "w2.pdf").write_bytes(make_pdf(W2_COLUMNS.strip().splitlines()))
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


def test_read_endpoint(client: FlaskClient) -> None:
    status, data = call(
        client, "get", "qb_tax_form_read", path="tax-forms/2025/w2.pdf"
    )
    assert status == HTTPStatus.OK.value, data
    assert data["form"] == "W-2"
    assert data["payer"] == "Acme Widgets Inc"
    assert data["tax_year"] == 2025
    assert data["method"] == "text"
    assert data["fields"]["wages"] == "52300.00"
    assert "Wage and Tax Statement" in data["text"]
    assert "isn't in the legal folder" in bad(
        client, "get", "qb_tax_form_read", path="tax-forms/none.pdf"
    )


def test_records(client: FlaskClient, ledger: Path) -> None:
    _, taxes = call(client, "get", "qb_taxes", year=2025)
    assert [(f["form"], f["tax_year"]) for f in taxes["forms"]] == [
        ("1099-INT", 2024),
        ("W-2", 2025),
    ]
    w2 = taxes["forms"][1]
    assert w2["fields"] == {"wages": "52300.00"}
    assert w2["payer"] == "Acme"
    _, later = call(client, "get", "qb_taxes", year=2027)
    assert later["forms"] == []

    good = {
        "path": "tax-forms/2025/w2.pdf",
        "tax_year": 2025,
        "form": "W-2",
        "payer": " Acme  Widgets ",
        "fields": {
            "wages": "$52,300",
            "fed_withheld": "6120.5",
            "ss_wages": "",
        },
    }

    def put(**kw: object) -> str:
        return bad(client, "put", "qb_tax_form", **{**good, **kw})

    assert "isn't in the legal folder" in put(path="../books.beancount")
    assert "isn't in the legal folder" in put(path="tax-forms/none.pdf")
    assert "the form is one of" in put(form="W-4")
    assert "looks like 2026" in put(tax_year=1999)
    assert "unknown boxes: ssn" in put(fields={"ssn": "1"})
    assert "wages is a number" in put(fields={"wages": "lots"})

    status, msg = call(client, "put", "qb_tax_form", **good)
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Saved the W-2 from Acme  Widgets."
    status, msg = call(
        client,
        "put",
        "qb_tax_form",
        **{**good, "path": "", "payer": "", "form": "1098-E"},
    )
    assert msg == "Saved the 1098-E."
    text = ledger.read_text()
    assert 'payer: "Acme Widgets"' in text
    assert 'wages: "52300.00"' in text
    assert 'fed_withheld: "6120.50"' in text
    assert "ss_wages" not in text

    _, taxes = call(client, "get", "qb_taxes", year=2025)
    saved = next(f for f in taxes["forms"] if f["payer"] == "Acme Widgets")
    assert "isn't in the books" in put(entry_hash="nope")
    status, msg = call(
        client,
        "put",
        "qb_tax_form",
        **{**good, "fields": {"wages": "1.00"}},
        entry_hash=saved["entry_hash"],
    )
    assert status == HTTPStatus.OK.value, msg
    assert msg == "Updated the W-2."
    _, taxes = call(client, "get", "qb_taxes", year=2025)
    saved = next(f for f in taxes["forms"] if f["payer"] == "Acme Widgets")
    assert saved["fields"] == {"wages": "1.00"}

    status, msg = call(
        client, "delete", "qb_tax_form", entry_hash=saved["entry_hash"]
    )
    assert status == HTTPStatus.OK.value
    assert "file is still" in msg
    assert "isn't in the books" in bad(
        client, "delete", "qb_tax_form", entry_hash=saved["entry_hash"]
    )

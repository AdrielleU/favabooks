"""Tax forms: read W-2s, 1099s and 1098s into the tax estimate (qb-fork).

A form's PDF (or photo) is uploaded to the ledger's private legal folder
(`legal/tax-forms/<tax year>/`) and read:

1. the PDF's own text (pypdf), which is how payroll and brokerage sites
   deliver forms;
2. for scans and photos, OCR: pages are rendered with pypdfium2 (the `ocr`
   extra) and read by the `tesseract` program, when both are installed.

The text is matched against each form's box labels. What's found is only a
suggestion: the user checks it, then saves a `custom "tax-form" "<path>"`
entry with string metadata (form, payer, tax_year, and one key per box).
The Owed & paid tab adds those amounts to the year's estimate.

For a single-owner LLC, 1099-NEC and 1099-K forms from clients report income
that is already in the books; they're kept to check the books against, not
added again.
"""

from __future__ import annotations

import datetime
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from decimal import Decimal
from decimal import InvalidOperation
from pathlib import Path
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
from fava.qb_contracts import inside
from fava.qb_contracts import legal_folder

if TYPE_CHECKING:  # pragma: no cover
    from fava.beans.abc import Custom
    from fava.beans.abc import Directive

FORM_TYPE = "tax-form"
#: Box values that feed the estimate (summed into the year's inputs).
ESTIMATE_KEYS = frozenset(
    {
        "wages",
        "fed_withheld",
        "state_withheld",
        "ss_wages",
        "medicare_wages",
        "interest",
        "ord_div",
        "qual_div",
        "lt_gain",
        "other_income",
        "student_loan_interest",
    }
)
#: Box values kept for reference only (already in the books, or itemized).
INFO_KEYS = frozenset(
    {
        "state_wages",
        "nec_income",
        "k_gross",
        "mortgage_interest",
    }
)
BOX_KEYS = ESTIMATE_KEYS | INFO_KEYS

_BOX = r"\bbox\s*{}\b"
_FED = [r"federal\s+income\s+tax\s+withheld", _BOX.format(4)]

#: Form → (detection pattern, [(box key, label patterns in order)]).
#: Order matters: the first form whose pattern matches wins.
FORMS: dict[str, tuple[str, list[tuple[str, list[str]]]]] = {
    "1099 (brokerage)": (
        (
            r"consolidated\s+1099|composite\s+(?:form\s+)?1099|"
            r"1099\s+composite|tax\s+information\s+statement"
        ),
        [
            ("interest", [r"interest\s+income", r"\binterest\b"]),
            ("ord_div", [r"total\s+ordinary\s+div\w*", r"ordinary\s+div\w*"]),
            ("qual_div", [r"qualified\s+div\w*"]),
            ("lt_gain", [r"total\s+capital\s+gain\s+distr\w*"]),
            ("fed_withheld", _FED[:1]),
        ],
    ),
    "W-2": (
        r"\bW-?2\b|wage\s+and\s+tax\s+statement",
        [
            (
                "wages",
                [
                    r"wages,?\s*tips,?\s*(?:and\s+)?other\s+comp\w*",
                    _BOX.format(1),
                ],
            ),
            ("fed_withheld", [*_FED[:1], _BOX.format(2)]),
            ("ss_wages", [r"social\s+security\s+wages", _BOX.format(3)]),
            (
                "medicare_wages",
                [r"medicare\s+wages(?:\s+and\s+tips)?", _BOX.format(5)],
            ),
            ("state_wages", [r"state\s+wages,?\s*tips", _BOX.format(16)]),
            ("state_withheld", [r"state\s+income\s+tax", _BOX.format(17)]),
        ],
    ),
    "1099-NEC": (
        r"1099-?NEC|nonemployee\s+compensation",
        [
            ("nec_income", [r"nonemployee\s+comp\w*", _BOX.format(1)]),
            ("fed_withheld", _FED),
        ],
    ),
    "1099-K": (
        r"1099-?K\b|payment\s+card\s+and\s+third\s+party",
        [
            (
                "k_gross",
                [
                    (
                        r"gross\s+amount\s+of\s+payment\s+card\S*(?:\s+"
                        r"third\s+party\s+network\s+transactions)?"
                    ),
                    r"\bbox\s*1a\b",
                ],
            ),
            ("fed_withheld", _FED),
        ],
    ),
    "1099-MISC": (
        r"1099-?MISC|miscellaneous\s+(?:information|income)",
        [
            ("other_income", [r"other\s+income", _BOX.format(3)]),
            ("fed_withheld", _FED),
        ],
    ),
    "1099-G": (
        r"1099-?G\b|certain\s+government\s+payments",
        [
            (
                "other_income",
                [r"unemployment\s+compensation", _BOX.format(1)],
            ),
            ("fed_withheld", _FED),
        ],
    ),
    "1099-INT": (
        r"1099-?INT|interest\s+income",
        [
            ("interest", [r"interest\s+income", r"\binterest\b"]),
            ("fed_withheld", _FED),
        ],
    ),
    "1099-DIV": (
        r"1099-?DIV|dividends\s+and\s+distributions",
        [
            (
                "ord_div",
                [
                    r"total\s+ordinary\s+div\w*",
                    r"ordinary\s+div\w*",
                    r"\bbox\s*1a\b",
                ],
            ),
            ("qual_div", [r"qualified\s+div\w*", r"\bbox\s*1b\b"]),
            (
                "lt_gain",
                [r"total\s+capital\s+gain\s+distr\w*", r"\bbox\s*2a\b"],
            ),
            ("fed_withheld", _FED),
        ],
    ),
    "1098-E": (
        r"1098-?E\b|student\s+loan\s+interest\s+(?:statement|received)",
        [
            (
                "student_loan_interest",
                [r"student\s+loan\s+interest\s+received", _BOX.format(1)],
            ),
        ],
    ),
    "1098": (
        r"\b1098\b|mortgage\s+interest\s+statement",
        [
            (
                "mortgage_interest",
                [r"mortgage\s+interest\s+received", _BOX.format(1)],
            ),
        ],
    ),
}

#: An amount with cents ("52,000.00", "$6200.00", "(12.50)").
_MONEY = re.compile(
    r"\(?-?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}\)?(?![\d%])"
)
_PAYER = re.compile(
    r"(?:employer|payer|lender|recipient['\u2019]s\s+lender|filer)"
    r"(?:['\u2019]s)?"
    r"(?:\s+name)?\s*[:\-]\s*(?P<name>[^\n,$]{2,80})",
    re.IGNORECASE,
)
_YEAR = re.compile(r"(?:tax|calendar)\s+year\s*:?\s*(20\d{2})", re.IGNORECASE)
_ANY_YEAR = re.compile(r"\b(20[1-3]\d)\b")
#: Below this much text, a PDF page is taken to be a scan.
MIN_TEXT = 40
#: Pages read with OCR at most (forms are one or two pages).
OCR_PAGES = 4
OCR_TIMEOUT = 120


# --- Reading -------------------------------------------------------------


def _pdf_text(path: Path) -> str:
    from pypdf import PdfReader  # noqa: PLC0415

    return "\n".join(
        page.extract_text() or "" for page in PdfReader(path).pages
    )


def ocr_available() -> bool:
    """Whether scans can be read: pypdfium2 and the tesseract program."""
    try:
        import pypdfium2  # type: ignore[import-untyped]  # noqa: F401, PLC0415
    except ImportError:  # pragma: no cover
        return False
    return shutil.which("tesseract") is not None


def _tesseract(image: Path) -> str:
    result = subprocess.run(
        [str(shutil.which("tesseract")), str(image), "stdout", "--psm", "4"],
        capture_output=True,
        text=True,
        timeout=OCR_TIMEOUT,
        check=False,
    )
    return result.stdout


def _ocr(path: Path) -> str:
    if path.suffix.lower() != ".pdf":
        return _tesseract(path)
    import pypdfium2 as pdfium  # noqa: PLC0415

    texts = []
    pdf = pdfium.PdfDocument(path)
    with tempfile.TemporaryDirectory() as tmp:
        for index in range(min(len(pdf), OCR_PAGES)):
            bitmap = pdf[index].render(scale=300 / 72, grayscale=True)
            raw = bytes(bitmap.buffer)
            rows = b"".join(
                raw[y * bitmap.stride : y * bitmap.stride + bitmap.width]
                for y in range(bitmap.height)
            )
            image = Path(tmp) / f"page{index}.pgm"
            image.write_bytes(
                b"P5 %d %d 255\n" % (bitmap.width, bitmap.height) + rows
            )
            texts.append(_tesseract(image))
    pdf.close()
    return "\n".join(texts)


def read_text(path: Path) -> tuple[str, str]:
    """The document's text and how it was read ("text", "ocr" or "none")."""
    if path.suffix.lower() == ".pdf":
        text = _pdf_text(path)
        if len(text.strip()) >= MIN_TEXT:
            return text, "text"
    if ocr_available():
        return _ocr(path), "ocr"
    return "", "none"


# --- Parsing -------------------------------------------------------------


def _amount(raw: str) -> str:
    negative = raw.strip().startswith("(") or "-" in raw
    number = re.sub(r"[^\d.]", "", raw)
    return f"-{number}" if negative else number


def detect_form(text: str) -> str:
    """The form type, or "" when the text matches none."""
    for form, (pattern, _) in FORMS.items():
        if re.search(pattern, text, re.IGNORECASE):
            return form
    return ""


def _label_spans(
    line: str, fields: list[tuple[str, list[str]]]
) -> list[tuple[int, str]]:
    spans = []
    for key, patterns in fields:
        for pattern in patterns:
            found = re.search(pattern, line, re.IGNORECASE)
            if found:
                spans.append((found.start(), key))
                break
    return sorted(spans)


def parse_boxes(text: str, form: str) -> dict[str, str]:
    """Box amounts found in the text for `form`, by box key."""
    fields = FORMS[form][1] if form in FORMS else []
    found: dict[str, str] = {}
    lines = [line for line in text.splitlines() if line.strip()]
    # A row of labels followed by a row of the same number of amounts.
    for i, line in enumerate(lines[:-1]):
        spans = _label_spans(line, fields)
        if len(spans) < 2 or _MONEY.search(line):
            continue
        amounts = _MONEY.findall(lines[i + 1])
        if len(amounts) == len(spans):
            for (_, key), raw in zip(spans, amounts, strict=True):
                found.setdefault(key, _amount(raw))
    # Otherwise: the first amount after the label, on its line or the next.
    for key, patterns in fields:
        if key in found:
            continue
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                after = text[match.end() : match.end() + 160]
                window = "\n".join(after.split("\n")[:2])
                amount = _MONEY.search(window)
                if amount:
                    found[key] = _amount(amount.group())
                    break
            if key in found:
                break
    return found


def payer_of(text: str) -> str:
    """The employer, payer or lender named on the form, if labelled."""
    match = _PAYER.search(text)
    return match.group("name").strip() if match else ""


def tax_year_of(text: str) -> int | None:
    """The tax year printed on the form, if any."""
    match = _YEAR.search(text)
    if match:
        return int(match.group(1))
    years = Counter(int(y) for y in _ANY_YEAR.findall(text))
    return years.most_common(1)[0][0] if years else None


class QbTaxFormRead(Struct, frozen=True):
    """What was read from a form: a suggestion to check."""

    path: str
    form: str
    payer: str
    tax_year: int | None
    fields: dict[str, str]
    #: "text" (the PDF's own text), "ocr", or "none" (nothing readable).
    method: str
    ocr_available: bool
    #: The start of the text read, to compare against.
    text: str


@api_endpoint
def get_qb_tax_form_read(path: str) -> QbTaxFormRead:
    """Read a form in the legal folder and suggest its boxes."""
    file = inside(legal_folder(), path)
    if not file.is_file():
        msg = "that file isn't in the legal folder"
        raise ValidationError(msg)
    text, method = read_text(file)
    form = detect_form(text)
    return QbTaxFormRead(
        path=path,
        form=form,
        payer=payer_of(text),
        tax_year=tax_year_of(text),
        fields=parse_boxes(text, form),
        method=method,
        ocr_available=ocr_available(),
        text=text[:4000],
    )


# --- Records -------------------------------------------------------------


class QbTaxForm(Struct, frozen=True):
    """A saved tax form."""

    entry_hash: str
    date: datetime.date
    path: str
    form: str
    payer: str
    tax_year: int
    fields: dict[str, str]


def _records() -> list[Custom]:
    return [
        c
        for c in g.ledger.all_entries_by_type.Custom
        if c.type == FORM_TYPE and c.values
    ]


def tax_forms(years: set[int]) -> list[QbTaxForm]:
    """Saved forms for the given tax years."""
    out = []
    for entry in _records():
        year = str(entry.meta.get("tax_year", ""))
        if not year.isdigit() or int(year) not in years:
            continue
        out.append(
            QbTaxForm(
                entry_hash=hash_entry(entry),
                date=entry.date,
                path=str(entry.values[0].value),
                form=str(entry.meta.get("form", "")),
                payer=str(entry.meta.get("payer", "")),
                tax_year=int(year),
                fields={
                    k: str(v) for k, v in entry.meta.items() if k in BOX_KEYS
                },
            )
        )
    return sorted(out, key=lambda f: (f.tax_year, f.form, f.payer))


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _clean_fields(fields: dict[str, str]) -> dict[str, str]:
    unknown = sorted(set(fields) - BOX_KEYS)
    if unknown:
        msg = f"unknown boxes: {', '.join(unknown)}"
        raise ValidationError(msg)
    out = {}
    for key, value in sorted(fields.items()):
        text = str(value).replace(",", "").replace("$", "").strip()
        if not text:
            continue
        try:
            number = Decimal(text)
        except InvalidOperation:
            msg = f"{key} is a number like 1234.56"
            raise ValidationError(msg) from None
        out[key] = f"{number:.2f}"
    return out


@api_endpoint
def put_qb_tax_form(
    path: str,
    tax_year: int,
    form: str,
    payer: str,
    fields: dict[str, str],
    entry_hash: str = "",
) -> str:
    """Save (or update) a checked tax form."""
    ledger = g.ledger
    ledger.changed()
    if path:
        file = inside(legal_folder(), path)
        if not file.is_file():
            msg = "that file isn't in the legal folder"
            raise ValidationError(msg)
    if form not in FORMS:
        msg = f"the form is one of: {', '.join(FORMS)}"
        raise ValidationError(msg)
    if not 2000 <= tax_year <= 2100:
        msg = "the tax year looks like 2026"
        raise ValidationError(msg)
    meta = {
        "form": form,
        "tax_year": str(tax_year),
        **({"payer": " ".join(payer.split())} if payer.strip() else {}),
        **_clean_fields(fields),
    }
    today = datetime.date.today()  # noqa: DTZ011
    if entry_hash:
        old = next(
            (c for c in _records() if hash_entry(c) == entry_hash), None
        )
        if old is None:
            msg = "that form isn't in the books (any more)"
            raise ValidationError(msg)
        sha256sum = get_entry_slice(old).sha256sum
        indent = " " * ledger.fava_options.indent
        source = f'{old.date} custom "{FORM_TYPE}" "{_quote(path)}"' + "".join(
            f'\n{indent}{key}: "{_quote(value)}"'
            for key, value in meta.items()
        )
        ledger.file.save_entry_slice(entry_hash, source, sha256sum)
        return f"Updated the {form}."
    entry = data.Custom(
        cast("dict[str, object]", meta),
        today,
        FORM_TYPE,
        [ValueType(path, str)],
    )
    ledger.file.insert_entries([cast("Directive", entry)])
    return (
        f"Saved the {form}{f' from {payer.strip()}' if payer.strip() else ''}."
    )


@api_endpoint
def delete_qb_tax_form(entry_hash: str) -> str:
    """Remove a saved form (the file stays)."""
    ledger = g.ledger
    ledger.changed()
    old = next((c for c in _records() if hash_entry(c) == entry_hash), None)
    if old is None:
        msg = "that form isn't in the books (any more)"
        raise ValidationError(msg)
    sha256sum = get_entry_slice(old).sha256sum
    ledger.file.delete_entry_slice(entry_hash, sha256sum)
    return "Removed the form; the file is still in the legal folder."

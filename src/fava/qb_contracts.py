"""Contracts: templates and signed legal documents (qb-fork).

Feeds Business filings → Contracts. Everything lives in the ledger's legal
folder, `legal/` next to the main ledger file unless a
`custom "legal-folder" "<path>"` entry says otherwise:

    legal/templates/   contract templates; `dist/manifest.json` (as written
                       by a contract build, see the contractpdfs layout) lists
                       them with versions, signers and the PDF for each name
                       variant. Other PDFs in the folder are listed as is.
    legal/signed/      signed PDFs (e.g. downloaded from Zoho Sign).

A signed PDF is tracked by one `custom "contract" "<path in legal/>"` entry
dated the day it was signed, with string metadata (counterparty, template,
expiry, renewal, ...). The PDF's SHA-256 is kept so a file changed after it
was recorded stands out. The folder is private business data: it belongs
with the ledger, never in this repository.
"""

from __future__ import annotations

import datetime
import hashlib
import json
from pathlib import Path
from typing import cast
from typing import TYPE_CHECKING

from beancount.core import data
from beancount.parser.grammar import ValueType
from flask import abort
from flask import request
from msgspec import Struct

from fava.beans.funcs import hash_entry
from fava.context import g
from fava.core.file import get_entry_slice
from fava.json_api import api_endpoint
from fava.json_api import validate_file
from fava.json_api import ValidationError
from fava.util import send_file_inline

if TYPE_CHECKING:  # pragma: no cover
    from flask.wrappers import Response

    from fava.beans.abc import Custom
    from fava.beans.abc import Directive

FOLDER_TYPE = "legal-folder"
CONTRACT_TYPE = "contract"
TEMPLATES = "templates"
SIGNED = "signed"
MANIFEST = Path("dist") / "manifest.json"
#: Files listed and served from the legal folder.
SUFFIXES = frozenset({".pdf", ".docx", ".doc", ".md", ".txt", ".png", ".jpg"})
#: Metadata a contract record may carry (all strings).
FIELDS = frozenset(
    {
        "counterparty",
        "title",
        "template",
        "template_version",
        "variant",
        "effective",
        "expires",
        "renewal",
        "notice_days",
        "status",
        "signed_via",
        "envelope",
        "value",
        "note",
    }
)
_DATE_FIELDS = ("effective", "expires")


class QbLegalFile(Struct, frozen=True):
    """A file in the legal folder."""

    #: Path relative to the legal folder ("signed/2026/acme-nda.pdf").
    path: str
    name: str
    size: int
    modified: datetime.date


class QbTemplateFile(Struct, frozen=True):
    """One rendering of a template ("llc", "dba", or "" for a plain file)."""

    variant: str
    path: str
    #: SHA-256 from the manifest ("" for a plain file).
    sha256: str
    exists: bool


class QbContractTemplate(Struct, frozen=True):
    """A contract template."""

    id: str
    title: str
    version: str
    #: Line of business or subfolder ("software", "services", ...).
    group: str
    standard: str
    #: Who signs, e.g. ["PROVIDER (us)", "CUSTOMER"].
    signers: list[str]
    files: list[QbTemplateFile]


class QbContract(Struct, frozen=True):
    """A signed document recorded in the ledger."""

    entry_hash: str
    #: Date signed (the entry date).
    date: datetime.date
    path: str
    fields: dict[str, str]
    #: The file is in the legal folder.
    exists: bool
    #: The file's SHA-256 no longer matches the one recorded.
    changed: bool


class QbContracts(Struct, frozen=True):
    """The legal folder: templates, signed files and their records."""

    today: datetime.date
    #: Where the folder is, as shown to the user ("" if there's no ledger).
    folder: str
    exists: bool
    templates: list[QbContractTemplate]
    #: Signed files with no record yet.
    unrecorded: list[QbLegalFile]
    contracts: list[QbContract]


# --- Folder --------------------------------------------------------------


def legal_folder() -> Path:
    """The ledger's legal folder (may not exist)."""
    ledger = g.ledger
    custom = [
        c
        for c in ledger.all_entries_by_type.Custom
        if c.type == FOLDER_TYPE and c.values
    ]
    name = str(custom[-1].values[0].value) if custom else "legal"
    return Path(ledger.join_path(name)).resolve()


def inside(root: Path, relative: str) -> Path:
    """The file at `relative` in `root`; refuses paths that leave it."""
    path = (root / relative).resolve()
    if not relative or not path.is_relative_to(root) or path == root:
        msg = "that file isn't in the legal folder"
        raise ValidationError(msg)
    return path


def _files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in SUFFIXES
        and not any(part.startswith(".") for part in p.parts)
        and not p.name.upper().startswith("README")
    )


def _file(root: Path, path: Path) -> QbLegalFile:
    stat = path.stat()
    return QbLegalFile(
        path=path.relative_to(root).as_posix(),
        name=path.name,
        size=stat.st_size,
        modified=datetime.datetime.fromtimestamp(stat.st_mtime).date(),  # noqa: DTZ006
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --- Templates -----------------------------------------------------------


def _signers(raw: object) -> list[str]:
    out = []
    for signer in raw if isinstance(raw, list) else []:
        if isinstance(signer, dict):
            role = str(signer.get("role", ""))
            us = signer.get("party") == "us"
            out.append(f"{role} (us)" if us else role)
    return out


def _manifest_templates(
    root: Path,
) -> tuple[list[QbContractTemplate], set[Path]]:
    base = root / TEMPLATES
    try:
        manifest = json.loads((base / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], set()
    templates = []
    used: set[Path] = set()
    entries = (
        manifest.get("templates", []) if isinstance(manifest, dict) else []
    )
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        files = []
        pdfs = entry.get("pdf", {})
        for variant, info in (pdfs if isinstance(pdfs, dict) else {}).items():
            if not isinstance(info, dict) or not info.get("path"):
                continue
            path = (base / str(info["path"])).resolve()
            if not path.is_relative_to(base.resolve()):
                continue
            used.add(path)
            files.append(
                QbTemplateFile(
                    variant=str(variant),
                    path=path.relative_to(root).as_posix(),
                    sha256=str(info.get("sha256", "")),
                    exists=path.is_file(),
                )
            )
        templates.append(
            QbContractTemplate(
                id=str(entry["id"]),
                title=str(entry.get("title") or entry["id"]),
                version=str(entry.get("version") or ""),
                group=str(entry.get("line_of_business") or ""),
                standard=str(entry.get("standard") or ""),
                signers=_signers(entry.get("signers")),
                files=files,
            )
        )
    return templates, used


def _templates(root: Path) -> list[QbContractTemplate]:
    templates, used = _manifest_templates(root)
    base = root / TEMPLATES
    for path in _files(base):
        # Sources and build output of a manifest-driven folder aren't
        # templates in their own right; loose PDFs are.
        if (
            path.resolve() in used
            or path.suffix.lower() != ".pdf"
            or path.relative_to(base).parts[0] in {"dist", "commonpaper"}
        ):
            continue
        relative = path.relative_to(base)
        templates.append(
            QbContractTemplate(
                id=path.stem,
                title=path.stem.replace("-", " ").replace("_", " "),
                version="",
                group=relative.parts[0] if len(relative.parts) > 1 else "",
                standard="",
                signers=[],
                files=[
                    QbTemplateFile(
                        variant="",
                        path=path.relative_to(root).as_posix(),
                        sha256="",
                        exists=True,
                    )
                ],
            )
        )
    return templates


# --- Records -------------------------------------------------------------


def _records() -> list[Custom]:
    return [
        c
        for c in g.ledger.all_entries_by_type.Custom
        if c.type == CONTRACT_TYPE and c.values
    ]


def _contract(root: Path, entry: Custom) -> QbContract:
    path = str(entry.values[0].value)
    fields = {
        key: str(value)
        for key, value in entry.meta.items()
        if key in FIELDS or key == "sha256"
    }
    recorded = fields.pop("sha256", "")
    try:
        file = inside(root, path)
    except ValidationError:
        file = None
    exists = file is not None and file.is_file()
    return QbContract(
        entry_hash=hash_entry(entry),
        date=entry.date,
        path=path,
        fields=fields,
        exists=exists,
        changed=bool(
            exists and recorded and file and _sha256(file) != recorded
        ),
    )


@api_endpoint
def get_qb_contracts() -> QbContracts:
    """Templates, signed files and contract records."""
    ledger = g.ledger
    ledger.changed()
    root = legal_folder()
    records = _records()
    recorded = {str(c.values[0].value) for c in records}
    main = Path(ledger.beancount_file_path).parent
    try:
        shown = root.relative_to(main.resolve()).as_posix()
    except ValueError:
        shown = str(root)
    return QbContracts(
        today=datetime.date.today(),  # noqa: DTZ011
        folder=shown,
        exists=root.is_dir(),
        templates=_templates(root),
        unrecorded=[
            _file(root, p)
            for p in _files(root / SIGNED)
            if p.relative_to(root).as_posix() not in recorded
        ],
        contracts=sorted(
            (_contract(root, c) for c in records),
            key=lambda c: c.date,
            reverse=True,
        ),
    )


def legal_file(relative: str) -> Response:
    """Send a file from the legal folder (the qb_legal_file route)."""
    root = legal_folder()
    try:
        path = inside(root, relative)
    except ValidationError:
        return abort(404)
    if path.suffix.lower() not in SUFFIXES or not path.is_file():
        return abort(404)
    return send_file_inline(str(path))


def _quote(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _clean(fields: dict[str, str]) -> dict[str, str]:
    unknown = sorted(set(fields) - FIELDS)
    if unknown:
        msg = f"unknown fields: {', '.join(unknown)}"
        raise ValidationError(msg)
    out = {
        key: " ".join(str(value).split())
        for key, value in sorted(fields.items())
        if str(value).strip()
    }
    if not out.get("counterparty"):
        msg = "enter who the contract is with"
        raise ValidationError(msg)
    for key in _DATE_FIELDS:
        if key in out:
            try:
                datetime.date.fromisoformat(out[key])
            except ValueError:
                msg = f"{key} looks like 2026-01-31"
                raise ValidationError(msg) from None
    if "notice_days" in out and not out["notice_days"].isdigit():
        msg = "notice days is a whole number"
        raise ValidationError(msg)
    return out


@api_endpoint
def put_qb_contract(
    path: str, date: str, fields: dict[str, str], entry_hash: str = ""
) -> str:
    """Record a signed file, or update its record (`entry_hash`)."""
    ledger = g.ledger
    ledger.changed()
    root = legal_folder()
    file = inside(root, path)
    if not file.is_file():
        msg = "that file isn't in the legal folder"
        raise ValidationError(msg)
    try:
        day = datetime.date.fromisoformat(date)
    except ValueError:
        msg = "the signed date looks like 2026-01-31"
        raise ValidationError(msg) from None
    meta = _clean(fields)
    meta["sha256"] = _sha256(file)
    relative = file.relative_to(root).as_posix()
    if entry_hash:
        old = next(
            (c for c in _records() if hash_entry(c) == entry_hash), None
        )
        if old is None:
            msg = "that record isn't in the books (any more)"
            raise ValidationError(msg)
        sha256sum = get_entry_slice(old).sha256sum
        indent = " " * ledger.fava_options.indent
        source = (
            f'{day} custom "{CONTRACT_TYPE}" "{_quote(relative)}"'
            + "".join(
                f'\n{indent}{key}: "{_quote(value)}"'
                for key, value in meta.items()
            )
        )
        ledger.file.save_entry_slice(entry_hash, source, sha256sum)
        return f"Updated the record for {file.name}."
    if any(str(c.values[0].value) == relative for c in _records()):
        msg = "that file is already recorded"
        raise ValidationError(msg)
    entry = data.Custom(
        cast("dict[str, object]", meta),
        day,
        CONTRACT_TYPE,
        [ValueType(relative, str)],
    )
    ledger.file.insert_entries([cast("Directive", entry)])
    return f"Recorded {file.name}."


@api_endpoint
def delete_qb_contract(entry_hash: str) -> str:
    """Remove a contract record (the file stays)."""
    ledger = g.ledger
    ledger.changed()
    old = next((c for c in _records() if hash_entry(c) == entry_hash), None)
    if old is None:
        msg = "that record isn't in the books (any more)"
        raise ValidationError(msg)
    sha256sum = get_entry_slice(old).sha256sum
    ledger.file.delete_entry_slice(entry_hash, sha256sum)
    return "Removed the record; the file is still in the legal folder."


#: Upload folders in the legal folder ("folder" form field).
UPLOAD_FOLDERS = frozenset({SIGNED, "w9", "tax-forms"})


@api_endpoint
def put_qb_contract_upload() -> str:
    """Save an uploaded file to legal/<signed, w9 or tax-forms>/<year>/."""
    upload, name = validate_file()
    kind = request.form.get("folder", SIGNED)
    if kind not in UPLOAD_FOLDERS:
        msg = f"upload to one of: {', '.join(sorted(UPLOAD_FOLDERS))}"
        raise ValidationError(msg)
    safe = Path(name).name.strip()
    if Path(safe).suffix.lower() not in SUFFIXES or safe.startswith("."):
        msg = f"upload a PDF or document ({', '.join(sorted(SUFFIXES))})"
        raise ValidationError(msg)
    root = legal_folder()
    # Tax forms are filed by tax year (a 2025 W-2 arrives in 2026).
    year = request.form.get("year", "")
    if not (year.isdigit() and len(year) == 4):
        year = str(datetime.date.today().year)  # noqa: DTZ011
    folder = root / kind / year
    target = folder / safe
    if target.exists():
        msg = f"{kind}/{folder.name}/{safe} already exists"
        raise ValidationError(msg)
    folder.mkdir(parents=True, exist_ok=True)
    upload.save(target)
    return target.relative_to(root).as_posix()

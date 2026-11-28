"""Render contract templates into upload-ready PDFs (Favabooks contracts).

    build.sh --root DIR              # everything, both name styles
    build.sh --root DIR cloud nda    # by file-name match
    build.sh --root DIR --docx       # also write editable .docx copies
    build.sh --root DIR --verify     # also prove the attached Standard
                                     # Terms are verbatim

DIR is a company's private templates folder (keep it with the books, never
in this repository):

Inputs (in DIR)
    parties.toml       who we are (legal name, entity, d/b/a), insured
                       amounts, and optionally `[build] folders = [...]`
    <folder>/**.md     templates, one folder per line of business; any .md
                       with front matter is a template (README etc. are not)
Inputs (here)
    commonpaper/standard-terms/**.md   Common Paper Standard Terms, verbatim

Outputs (in DIR), mirroring the folders
    dist/llc/<folder>/   we appear by our legal name
    dist/dba/<folder>/   we appear as "<legal name> d/b/a <trade name>"
    dist/manifest.json   what Favabooks' Contracts tab lists

A cover page names the Standard Terms it incorporates in its front matter
(`terms:`); they are appended after the signature block, marked "attached for
convenience", exactly as Common Paper's own combined downloads do. The text is
copied, never retyped: only list numbering is generated, and `--verify`
compares the rendered words back against the source Markdown.

Markdown subset (shared by both renderers so they cannot disagree):

    ---                          front matter until the next ---
    # / ##                       headings
    - item                       bullet
    | a | b |                    table; first row is the header; <br> breaks a cell
    **bold**                     bold
    [[Field]]                    placeholder, highlighted; fill before sending
    {{TM}} {{TM_FULL}} ...       our identity, from parties.toml (see TOKENS)
    ::parties tm:ROLE | other:ROLE     party-details table (legal name, entity, d/b/a)
    ::sign tm:ROLE | other:ROLE        signature table, one column per party

Each signature column also carries invisible anchor strings (`\\sig_tm\\`,
`\\name_tm\\`, `\\title_tm\\`, `\\date_tm\\`, and `_other`) for providers that
place fields on anchor text (DocuSign anchor tabs). Zoho Sign templates get
their fields placed once by hand in its template editor.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path
from typing import TYPE_CHECKING

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches
from docx.shared import Pt
from docx.shared import RGBColor
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import CondPageBreak
from reportlab.platypus import KeepTogether
from reportlab.platypus import ListFlowable
from reportlab.platypus import ListItem
from reportlab.platypus import PageBreak
from reportlab.platypus import Paragraph
from reportlab.platypus import SimpleDocTemplate
from reportlab.platypus import Spacer
from reportlab.platypus import Table
from reportlab.platypus import TableStyle

if TYPE_CHECKING:
    from docx.text.paragraph import Paragraph as DocxParagraph
    from reportlab.pdfgen.canvas import Canvas

# Fixed dates and document IDs: an unchanged template rebuilds to the same
# bytes, so a PDF's SHA-256 names the exact template text it came from.
rl_config.invariant = 1

HERE = Path(__file__).resolve().parent
TERMS_DIR = HERE / "commonpaper" / "standard-terms"
#: The templates folder; set from --root in main().
ROOT = Path.cwd()
DIST = ROOT / "dist"
#: Folders in ROOT that never hold templates.
NOT_TEMPLATES = frozenset({"dist", "commonpaper"})
STYLES = ("llc", "dba")

PLACEHOLDER = re.compile(r"\[\[([^\]]+)\]\]")
BOLD = re.compile(r"\*\*(.+?)\*\*")
LIST_ITEM = re.compile(r"^( *)(\d+|[a-z]{1,4})\.\s+(.*)$")
MD_LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


# ------------------------------------------------------------------ identity


def identity(style: str, folder: str = "") -> dict[str, str]:
    """Who signs documents in `folder`.

    `[provider]` is the default. A table `[provider.<folder>]` overrides any of
    its keys for that folder only -- the hook for the day a line of business
    becomes its own company: add `[provider.<folder>]` with the new legal
    name, entity and dba, and that folder's documents name it while the
    others keep the original company. No template changes.
    """
    cfg = tomllib.loads((ROOT / "parties.toml").read_text(encoding="utf-8"))
    base = {
        k: v for k, v in cfg["provider"].items() if not isinstance(v, dict)
    }
    p = {**base, **cfg["provider"].get(folder, {})}
    # A company with no trade name has only one style; print its legal name.
    if not p.get("dba"):
        style = "llc"
        p["dba"] = p["legal_name"]
    ins = cfg.get("insurance", {})

    def amount(key: str) -> str:
        # An unset limit stays a highlighted field: a blank must never print as $0.
        v = ins.get(key)
        return f"${v:,}" if isinstance(v, int) and v > 0 else "[[$ amount]]"

    short = (
        p["legal_name"]
        if style == "llc"
        else f"{p['legal_name']} d/b/a {p['dba']}"
    )
    full = f"{p['legal_name']}, {p['entity']}"
    if style == "dba":
        full += f", doing business as {p['dba']}"
    return {
        "TM": short,
        "TM_FULL": full,
        "TM_LEGAL": p["legal_name"],
        "TM_ENTITY": p["entity"].removeprefix("a ").removeprefix("an "),
        "TM_DBA": p["dba"] if style == "dba" else "None",
        "TM_BRAND": p["dba"],
        "TM_NOTICE": p["notice"],
        "TM_SECURITY": p["security_contact"],
        "TM_SUPPORT": p["support_contact"],
        "TM_SUBPROCESSORS": p["subprocessor_list"],
        "INS_CYBER_OCC": amount("cyber_per_claim"),
        "INS_CYBER_AGG": amount("cyber_aggregate"),
        "INS_EO_OCC": amount("tech_eo_per_claim"),
        "INS_EO_AGG": amount("tech_eo_aggregate"),
        "INS_GL_OCC": amount("general_liability_per_occurrence"),
        "INS_GL_AGG": amount("general_liability_aggregate"),
    }


def substitute(text: str, ident: dict[str, str]) -> str:
    def repl(m: re.Match) -> str:
        key = m.group(1)
        if key not in ident:
            raise KeyError(f"unknown token {{{{{key}}}}}")
        return ident[key]

    return re.sub(r"\{\{([A-Z_]+)\}\}", repl, text)


# -------------------------------------------------------------------- parsing


def parse_doc(text: str) -> tuple[dict[str, str], list[tuple]]:
    meta: dict[str, str] = {}
    if text.startswith("---"):
        head, text = text[3:].split("\n---", 1)
        for line in head.strip().splitlines():
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    blocks: list[tuple] = []
    para: list[str] = []
    bullets: list[str] = []
    table: list[list[str]] = []

    def flush() -> None:
        nonlocal para, bullets, table
        if para:
            blocks.append(("p", " ".join(para)))
            para = []
        if bullets:
            blocks.append(("ul", bullets))
            bullets = []
        if table:
            blocks.append(("table", table))
            table = []

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
        elif line.startswith("## "):
            flush()
            blocks.append(("h2", line[3:]))
        elif line.startswith("# "):
            flush()
            blocks.append(("h1", line[2:]))
        elif line.startswith(("::parties ", "::sign ")):
            flush()
            kind, rest = line[2:].split(" ", 1)
            cols = []
            for part in rest.split("|"):
                key, role = part.strip().split(":", 1)
                cols.append((key.strip(), role.strip()))
            blocks.append((kind, cols))
        elif line.startswith("::pagebreak"):
            flush()
            blocks.append(("pagebreak", None))
        elif line.startswith("|"):
            if para or bullets:
                flush()
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):
                table.append(cells)
        elif line.lstrip().startswith("- "):
            if para:
                blocks.append(("p", " ".join(para)))
                para = []
            bullets.append(line.lstrip()[2:])
        elif bullets and raw.startswith("  "):
            bullets[-1] += " " + line.strip()
        else:
            para.append(line.strip())
    flush()
    return meta, blocks


def clean_terms_text(s: str) -> str:
    """Common Paper's HTML-in-Markdown to our inline subset. Words untouched."""
    s = re.sub(r'<span class="header_[23]"[^>]*>(.*?)</span>', r"**\1**", s)
    s = re.sub(r"<span[^>]*>(.*?)</span>", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = MD_LINK.sub(
        lambda m: (
            m.group(1)
            if m.group(1) == m.group(2) or m.group(2).endswith(m.group(1))
            else f"{m.group(1)} ({m.group(2)})"
        ),
        s,
    )
    return s.replace("****", "")


def parse_terms(path: Path) -> tuple[str, list[tuple]]:
    """Standard Terms -> ('clause', level, number, text) blocks, numbering generated."""
    title = ""
    blocks: list[tuple] = []
    counters = [0, 0, 0]
    current: list | None = None

    def flush() -> None:
        nonlocal current
        if current:
            blocks.append(tuple(current))
            current = None

    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.startswith("# "):
            title = raw[2:].strip()
            continue
        if not raw.strip():
            flush()
            continue
        m = LIST_ITEM.match(raw)
        if m:
            flush()
            level = min(len(m.group(1)) // 4, 2)
            counters[level] += 1
            for deeper in range(level + 1, 3):
                counters[deeper] = 0
            if level == 0:
                number = f"{counters[0]}."
            elif level == 1:
                number = f"{counters[0]}.{counters[1]}"
            else:
                number = (
                    f"({m.group(2)})"
                    if m.group(2).isalpha()
                    else f"({counters[2]})"
                )
            current = ["clause", level, number, clean_terms_text(m.group(3))]
        elif current is not None:
            current[3] += " " + clean_terms_text(raw.strip())
        else:
            blocks.append(("p", clean_terms_text(raw.strip())))
    flush()
    return title, blocks


# ------------------------------------------------------------------------ PDF


#: Deal mode (--fill): unfilled fields print as a label and a writing line,
#: to fill in a PDF editor (e.g. Stirling PDF) or the e-signature tool.
BLANKS = False
#: Deal mode: text for each `[[field]]`, keyed by the text in the brackets.
FILLS: dict[str, str] = {}


def apply_fills(s: str) -> str:
    """Fill a deal's values into `[[field]]` placeholders."""
    return PLACEHOLDER.sub(lambda m: FILLS.get(m.group(1), m.group(0)), s)


def blank_markup(match: re.Match) -> str:
    label = match.group(1)
    if not BLANKS:
        return f'<font backColor="#FFF2B3">[{label}]</font>'
    return (
        f'<font backColor="#FFF2B3"><font size="6.5">{label}:</font>'
        " ________________________</font>"
    )


def pdf_markup(s: str) -> str:
    s = apply_fills(s)
    s = (
        s.replace("&", "&amp;")
        .replace("<br>", "\x00")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    s = s.replace("\x00", "<br/>")
    s = BOLD.sub(r"<b>\1</b>", s)
    return PLACEHOLDER.sub(blank_markup, s)


def party_cell(key: str, ident: dict[str, str], field: str) -> str:
    if key == "tm":
        return {
            "name": ident["TM_LEGAL"],
            "entity": ident["TM_ENTITY"],
            "dba": ident["TM_DBA"],
            "short": ident["TM"],
        }[field]
    return {
        "name": "[[Legal name of entity]]",
        "entity": "[[Entity type and state, e.g. Arizona limited liability company]]",
        "dba": "[[Trade name, or None]]",
        "short": "[[Legal name, plus d/b/a if any]]",
    }[field]


def build_pdf(
    meta: dict, blocks: list, terms: list, ident: dict, out: Path
) -> None:
    ss = getSampleStyleSheet()
    body = ParagraphStyle(
        "body",
        parent=ss["BodyText"],
        fontName="Times-Roman",
        fontSize=10.5,
        leading=14,
        spaceAfter=6,
    )
    small = ParagraphStyle(
        "small", parent=body, fontSize=9.5, leading=12, spaceAfter=0
    )
    h1 = ParagraphStyle(
        "h1",
        parent=body,
        fontName="Times-Bold",
        fontSize=16,
        leading=20,
        alignment=TA_CENTER,
        spaceAfter=4,
    )
    sub = ParagraphStyle(
        "sub",
        parent=body,
        alignment=TA_CENTER,
        fontSize=9.5,
        textColor=colors.HexColor("#555555"),
        spaceAfter=14,
    )
    h2 = ParagraphStyle(
        "h2",
        parent=body,
        fontName="Times-Bold",
        fontSize=11.5,
        leading=15,
        spaceBefore=8,
        spaceAfter=4,
    )
    anchor = ParagraphStyle(
        "anchor",
        parent=body,
        fontSize=4,
        leading=5,
        textColor=colors.white,
        spaceAfter=0,
    )
    clause = [
        ParagraphStyle(
            f"c{i}",
            parent=body,
            fontSize=10,
            leading=13,
            leftIndent=22 * i + 22,
            firstLineIndent=-22,
        )
        for i in range(3)
    ]

    footer = f"{meta['id']} · {meta['title']} · v{meta['version']}"
    attribution = meta.get("standard", "")

    def on_page(canvas: Canvas, doc: SimpleDocTemplate) -> None:
        canvas.saveState()
        canvas.setFont("Times-Roman", 8)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(inch, 0.55 * inch, footer)
        canvas.drawRightString(
            LETTER[0] - inch, 0.55 * inch, f"Page {doc.page}"
        )
        if attribution:
            canvas.drawString(
                inch,
                0.4 * inch,
                f"{attribution} · Common Paper, Inc. · CC BY 4.0",
            )
        canvas.restoreState()

    grid = TableStyle(
        [
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#999999")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
    )
    width = LETTER[0] - 2 * inch
    story: list = []
    for kind, *rest in blocks:
        val = rest[0] if rest else None
        if kind == "h1":
            story.append(Paragraph(pdf_markup(val), h1))
            story.append(Paragraph(pdf_markup(meta.get("subtitle", "")), sub))
        elif kind == "h2":
            story += [
                CondPageBreak(1.2 * inch),
                Paragraph(pdf_markup(val), h2),
            ]
        elif kind == "p":
            story.append(Paragraph(pdf_markup(val), body))
        elif kind == "pagebreak":
            story.append(PageBreak())
        elif kind == "ul":
            story.append(
                ListFlowable(
                    [
                        ListItem(Paragraph(pdf_markup(b), body), leftIndent=14)
                        for b in val
                    ],
                    bulletType="bullet",
                    start="•",
                    leftIndent=14,
                    bulletFontSize=8,
                )
            )
        elif kind == "table":
            ncols = len(val[0])
            widths = (
                [width * 0.28] + [width * 0.72 / (ncols - 1)] * (ncols - 1)
                if ncols > 1
                else [width]
            )
            # A table row cannot break across pages in reportlab, and an "Other
            # Changes" cell can run past a page. Split long cells at <br> into
            # continuation rows so the table flows; the words are unchanged.
            split: list[list[str]] = []
            for r in val:
                if ncols != 2 or len(r[1]) <= 1500:
                    split.append(list(r))
                    continue
                chunks: list[str] = []
                cur = ""
                for piece in r[1].split("<br>"):
                    if cur and len(cur) + len(piece) > 1500:
                        chunks.append(cur)
                        cur = piece
                    else:
                        cur = f"{cur}<br>{piece}" if cur else piece
                chunks.append(cur)
                split.append([r[0], chunks[0]])
                split += [["(continued)", c] for c in chunks[1:]]
            rows = [
                [Paragraph(pdf_markup(c), small) for c in r] for r in split
            ]
            t = Table(rows, repeatRows=1, hAlign="LEFT", colWidths=widths)
            t.setStyle(grid)
            story += [t, Spacer(1, 8)]
        elif kind == "parties":
            rows = [[""] + [f"**{role}**" for _, role in val]]
            for label, field in (
                ("Legal name", "name"),
                ("Entity type and state", "entity"),
                ("Doing business as (d/b/a)", "dba"),
            ):
                rows.append(
                    [label] + [party_cell(k, ident, field) for k, _ in val]
                )
            t = Table(
                [[Paragraph(pdf_markup(c), small) for c in r] for r in rows],
                hAlign="LEFT",
                colWidths=[width * 0.28] + [width * 0.36] * len(val),
            )
            t.setStyle(grid)
            story += [t, Spacer(1, 8)]
        elif kind == "sign":
            head = [""] + [
                f"**{role}:** {party_cell(k, ident, 'short')}"
                for k, role in val
            ]
            rows = [head]
            for label, field in (
                ("Signature", "sig"),
                ("Print Name", "name"),
                ("Title", "title"),
                ("Notice Address", "notice"),
                ("Date", "date"),
            ):
                row = [Paragraph(label, small)]
                for key, _ in val:
                    cell = []
                    if field != "notice":
                        cell.append(Paragraph(f"\\{field}_{key}\\", anchor))
                    elif key == "tm":
                        cell.append(Paragraph(ident["TM_NOTICE"], small))
                    cell.append(Spacer(1, 16 if field == "sig" else 6))
                    row.append(cell)
                rows.append(row)
            rows[0] = [Paragraph(pdf_markup(c), small) for c in head]
            t = Table(
                rows,
                hAlign="LEFT",
                colWidths=[width * 0.22] + [width * 0.39] * len(val),
            )
            t.setStyle(grid)
            story.append(KeepTogether([Spacer(1, 8), t]))

    for title, version_label, tblocks in terms:
        story.append(PageBreak())
        story.append(Paragraph(pdf_markup(title), h1))
        story.append(Paragraph(pdf_markup(version_label), sub))
        for kind, *rest in tblocks:
            if kind == "clause":
                level, number, text = rest
                story.append(
                    Paragraph(
                        f"{number}&nbsp;&nbsp;{pdf_markup(text)}",
                        clause[level],
                    )
                )
            else:
                story.append(Paragraph(pdf_markup(rest[0]), body))

    SimpleDocTemplate(
        str(out),
        pagesize=LETTER,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=0.9 * inch,
        bottomMargin=0.9 * inch,
        title=meta["title"],
        author=ident["TM"],
        subject=f"{meta['id']} v{meta['version']}",
    ).build(story, onFirstPage=on_page, onLaterPages=on_page)


# ----------------------------------------------------------------------- DOCX


def docx_runs(par: DocxParagraph, s: str, size: float = 10.5) -> None:
    for li, line in enumerate(s.split("<br>")):
        if li:
            par.add_run().add_break()
        for i, chunk in enumerate(BOLD.split(line)):
            for j, piece in enumerate(PLACEHOLDER.split(chunk)):
                if not piece:
                    continue
                run = par.add_run(f"[{piece}]" if j % 2 else piece)
                run.bold = bool(i % 2)
                run.font.size = Pt(size)
                if j % 2:
                    run.font.highlight_color = 7  # yellow


def build_docx(
    meta: dict, blocks: list, terms: list, ident: dict, out: Path
) -> None:
    doc = Document()
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(10.5)
    foot = doc.sections[0].footer.paragraphs[0]
    foot.text = f"{meta['id']} · {meta['title']} · v{meta['version']}"
    if meta.get("standard"):
        foot.text += f"\n{meta['standard']} · Common Paper, Inc. · CC BY 4.0"

    def centered(text: str, size: float, bold: bool) -> None:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(text)
        r.bold, r.font.size = bold, Pt(size)

    def grid(rows: list[list[str]]) -> None:
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        for ri, row in enumerate(rows):
            for ci, c in enumerate(row):
                docx_runs(
                    t.cell(ri, ci).paragraphs[0],
                    f"**{c}**" if ri == 0 and c else c,
                    9.5,
                )
        doc.add_paragraph()

    for kind, *rest in blocks:
        val = rest[0] if rest else None
        if kind == "h1":
            centered(val, 16, True)
            centered(meta.get("subtitle", ""), 9.5, False)
        elif kind == "h2":
            p = doc.add_paragraph()
            r = p.add_run(val)
            r.bold, r.font.size = True, Pt(11.5)
        elif kind == "p":
            docx_runs(doc.add_paragraph(), val)
        elif kind == "pagebreak":
            doc.add_page_break()
        elif kind == "ul":
            for b in val:
                docx_runs(doc.add_paragraph(style="List Bullet"), b)
        elif kind == "table":
            grid(val)
        elif kind == "parties":
            rows = [[""] + [role for _, role in val]]
            for label, field in (
                ("Legal name", "name"),
                ("Entity type and state", "entity"),
                ("Doing business as (d/b/a)", "dba"),
            ):
                rows.append(
                    [label] + [party_cell(k, ident, field) for k, _ in val]
                )
            grid(rows)
        elif kind == "sign":
            rows = [
                [""]
                + [
                    f"{role}: {party_cell(k, ident, 'short')}"
                    for k, role in val
                ]
            ]
            for label in (
                "Signature",
                "Print Name",
                "Title",
                "Notice Address",
                "Date",
            ):
                rows.append(
                    [label]
                    + [
                        ident["TM_NOTICE"]
                        if (label == "Notice Address" and k == "tm")
                        else ""
                        for k, _ in val
                    ]
                )
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci, c in enumerate(row):
                    cell = t.cell(ri, ci)
                    docx_runs(
                        cell.paragraphs[0],
                        f"**{c}**" if ri == 0 and c else c,
                        9.5,
                    )
                    field = {
                        "Signature": "sig",
                        "Print Name": "name",
                        "Title": "title",
                        "Date": "date",
                    }.get(row[0])
                    if ri and ci and field:
                        a = cell.paragraphs[0].add_run(
                            f"\\{field}_{val[ci - 1][0]}\\"
                        )
                        a.font.size = Pt(4)
                        a.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for title, version_label, tblocks in terms:
        doc.add_page_break()
        centered(title, 16, True)
        centered(version_label, 9.5, False)
        for kind, *rest in tblocks:
            p = doc.add_paragraph()
            if kind == "clause":
                level, number, text = rest
                p.paragraph_format.left_indent = Inches(0.3 * level + 0.3)
                p.paragraph_format.first_line_indent = Inches(-0.3)
                docx_runs(p, f"{number}  {text}", 10)
            else:
                docx_runs(p, rest[0], 10)
    doc.core_properties.title = meta["title"]
    doc.core_properties.author = ident["TM"]
    doc.save(str(out))


# --------------------------------------------------------------------- verify


def words(s: str) -> list[str]:
    return re.findall(r"[A-Za-z][A-Za-z']+", s.replace("\u2019", "'"))


def verify_terms(pdf: Path, term_files: list[Path]) -> list[str]:
    """Every word of every attached Standard Terms file, in order, in the PDF."""
    import difflib

    from pypdf import PdfReader

    text = " ".join(p.extract_text() for p in PdfReader(str(pdf)).pages)
    rendered = words(re.sub(r"\s+", " ", text))
    problems = []
    for f in term_files:
        # Links are normalised the way the renderer prints them (a link whose
        # text IS its URL appears once); every other word is compared as-is.
        src = words(
            re.sub(
                r"<[^>]+>",
                " ",
                MD_LINK.sub(
                    lambda m: (
                        m.group(1)
                        if m.group(1) == m.group(2)
                        or m.group(2).endswith(m.group(1))
                        else f"{m.group(1)} ({m.group(2)})"
                    ),
                    f.read_text(encoding="utf-8"),
                ),
            )
        )
        sm = difflib.SequenceMatcher(None, src, rendered, autojunk=False)
        matched = sum(b.size for b in sm.get_matching_blocks())
        if matched != len(src):
            problems.append(
                f"{pdf.name}: {f.name} {matched}/{len(src)} words found"
            )
    return problems


# ------------------------------------------------------------------- manifest


def write_manifest(all_sources: list[Path]) -> Path:
    """dist/manifest.json: what an app needs to list, send and track templates.

    Covers every template (not only the ones just rebuilt). No timestamps, so
    an unchanged rebuild leaves the file byte-identical; `sha256` is what tells
    a signed copy's template version apart from a later edit.
    """
    import hashlib
    import json

    entries = []
    for src in all_sources:
        raw = src.read_text(encoding="utf-8")
        meta, _ = parse_doc(raw)
        rel = src.relative_to(ROOT)
        signers = []
        for line in raw.splitlines():
            if line.startswith("::sign "):
                for part in line[7:].split("|"):
                    key, role = part.strip().split(":", 1)
                    signers.append(
                        {
                            "party": "us"
                            if key.strip() == "tm"
                            else "counterparty",
                            "role": role.strip(),
                        }
                    )
                break  # a document may repeat its block; roles are the same
        pdfs = {}
        for style in STYLES:
            pdf = DIST / style / rel.with_suffix(".pdf")
            if pdf.exists():
                pdfs[style] = {
                    "path": str(pdf.relative_to(ROOT)),
                    "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
                }
        entries.append(
            {
                "id": meta.get("id"),
                "title": meta.get("title"),
                "version": meta.get("version"),
                "line_of_business": rel.parts[0],
                "source": str(rel),
                "standard": meta.get("standard") or None,
                "standard_terms": [
                    t.strip()
                    for t in meta.get("terms", "").split(",")
                    if t.strip()
                ],
                "signature_blocks": raw.count("::sign "),
                "signers": signers,
                "fields_to_fill": sorted(set(PLACEHOLDER.findall(raw))),
                "pdf": pdfs,
            }
        )
    out = DIST / "manifest.json"
    out.write_text(
        json.dumps({"templates": entries}, indent=2) + "\n", encoding="utf-8"
    )
    return out


# ----------------------------------------------------------------------- main


def template_folders() -> list[str]:
    """`[build] folders` from parties.toml, else every subfolder in order."""
    cfg = tomllib.loads((ROOT / "parties.toml").read_text(encoding="utf-8"))
    listed = cfg.get("build", {}).get("folders")
    if listed:
        return [str(f) for f in listed]
    return sorted(
        p.name
        for p in ROOT.iterdir()
        if p.is_dir()
        and p.name not in NOT_TEMPLATES
        and not p.name.startswith(".")
    )


def attached_terms(meta: dict[str, str]) -> tuple[list[Path], list[tuple]]:
    """The Standard Terms a cover page names, parsed for the PDF."""
    term_files = [
        TERMS_DIR / t.strip()
        for t in meta.get("terms", "").split(",")
        if t.strip()
    ]
    terms = []
    for tf in term_files:
        title, tblocks = parse_terms(tf)
        terms.append(
            (
                f"{title} Standard Terms",
                (
                    f"{meta.get('standard', '')}: attached for "
                    "convenience; incorporated by reference as posted "
                    "at commonpaper.com"
                ),
                tblocks,
            )
        )
    return term_files, terms


def fill_deal(deal_file: Path, sources: list[Path], *, verify: bool) -> int:
    """Render one template for one deal from a TOML fill file.

    The file names the template `id`, the name `style` (llc or dba), the
    `output` PDF (relative to the file) and `[values]`: text for each
    `[[field]]`, keyed by the text between the brackets (the other party's
    details use "Legal name of entity", "Entity type and state, e.g. ...",
    "Trade name, or None" and "Legal name, plus d/b/a if any"). Fields left
    out print as a label and a blank line, to fill before sending.
    """
    global BLANKS  # noqa: PLW0603
    deal = tomllib.loads(deal_file.read_text(encoding="utf-8"))
    src = next(
        (
            s
            for s in sources
            if parse_doc(s.read_text(encoding="utf-8"))[0].get("id")
            == deal.get("template")
        ),
        None,
    )
    if src is None:
        print(f"no template with id {deal.get('template')!r}", file=sys.stderr)
        return 1
    style = deal.get("style", "dba")
    if style not in STYLES:
        print(f"style is one of {STYLES}", file=sys.stderr)
        return 1
    ident = identity(style, src.relative_to(ROOT).parts[0])
    FILLS.clear()
    FILLS.update({str(k): str(v) for k, v in deal.get("values", {}).items()})
    BLANKS = True
    text = substitute(src.read_text(encoding="utf-8"), ident)
    meta, blocks = parse_doc(text)
    term_files, terms = attached_terms(meta)
    out = (deal_file.parent / deal["output"]).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    build_pdf(meta, blocks, terms, ident, out)
    failures = verify_terms(out, term_files) if verify and term_files else []
    fields = set(PLACEHOLDER.findall(text))
    if "::parties" in text or "::sign" in text:
        fields |= {
            PLACEHOLDER.findall(party_cell("other", ident, f))[0]
            for f in ("name", "entity", "dba", "short")
        }
    unknown = sorted(set(FILLS) - fields)
    left = sorted(fields - set(FILLS))
    print(f"{src.relative_to(ROOT)} ({style}) -> {out}")
    if unknown:
        print("  not in the template (ignored): " + ", ".join(unknown))
    print("  left blank to fill: " + (", ".join(left) if left else "none"))
    if verify:
        print(
            "verify: "
            + (
                "all attached Standard Terms verbatim"
                if not failures
                else "FAILED\n  " + "\n  ".join(failures)
            )
        )
    return 1 if failures else 0


def main() -> int:
    global ROOT, DIST  # noqa: PLW0603
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="the templates folder (with parties.toml)",
    )
    ap.add_argument("select", nargs="*", help="substring of a file name")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument(
        "--docx", action="store_true", help="also write editable .docx copies"
    )
    ap.add_argument(
        "--fill",
        type=Path,
        help="a deal's TOML fill file: render one filled-in PDF to send",
    )
    args = ap.parse_args()
    ROOT = args.root.resolve()
    DIST = ROOT / "dist"
    if not (ROOT / "parties.toml").is_file():
        print(f"{ROOT}: no parties.toml here", file=sys.stderr)
        return 1

    sources = [
        s
        for folder in template_folders()
        for s in sorted((ROOT / folder).rglob("*.md"))
        if s.read_text(encoding="utf-8").startswith("---")
    ]
    all_sources = list(sources)
    if args.fill:
        return fill_deal(args.fill.resolve(), all_sources, verify=args.verify)
    if args.select:
        sources = [
            s
            for s in sources
            if any(x.lower() in s.stem.lower() for x in args.select)
        ]
    if not sources:
        print("no templates matched", file=sys.stderr)
        return 1

    failures: list[str] = []
    for style in STYLES:
        for src in sources:
            ident = identity(style, src.relative_to(ROOT).parts[0])
            meta, blocks = parse_doc(
                substitute(src.read_text(encoding="utf-8"), ident)
            )
            for key in ("id", "title", "version"):
                if key not in meta:
                    print(
                        f"{src.name}: front matter is missing '{key}'",
                        file=sys.stderr,
                    )
                    return 1
            term_files, terms = attached_terms(meta)
            out = DIST / style / src.relative_to(ROOT).with_suffix(".pdf")
            out.parent.mkdir(parents=True, exist_ok=True)
            build_pdf(meta, blocks, terms, ident, out)
            if args.docx:
                build_docx(
                    meta, blocks, terms, ident, out.with_suffix(".docx")
                )
            if args.verify and term_files:
                failures += verify_terms(out, term_files)
            if style == STYLES[0]:
                n = len(
                    set(PLACEHOLDER.findall(src.read_text(encoding="utf-8")))
                )
                print(
                    f"{src.relative_to(ROOT)}: {n} fields to fill"
                    + (
                        f", + {len(term_files)} Standard Terms attached"
                        if term_files
                        else ""
                    )
                )
    print(
        f"built {len(sources)} templates x {len(STYLES)} name styles -> {DIST}"
    )
    print(f"manifest: {write_manifest(all_sources).relative_to(ROOT)}")
    if args.verify:
        print(
            "verify: "
            + (
                "all attached Standard Terms verbatim"
                if not failures
                else "FAILED\n  " + "\n  ".join(failures)
            )
        )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

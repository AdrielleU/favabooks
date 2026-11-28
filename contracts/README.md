# Contract templates builder

Turns a company's contract templates (Markdown cover pages) into
upload-ready PDFs for e-signature (Zoho Sign, DocuSign), with
[Common Paper](https://commonpaper.com/standards/)'s attorney-drafted
Standard Terms attached word for word. Favabooks' **Business filings →
Contracts** tab lists the result and tracks the signed copies.

> **Not legal advice.** Common Paper's Standard Terms are used verbatim
> (CC BY 4.0, see `commonpaper/SOURCES.md`); your cover pages and any
> changes to them need review by your own attorney.

## What lives where

| Here, in Favabooks (public) | With your books (private) |
| --- | --- |
| `build.py`, `build.sh`: the builder | `legal/templates/parties.toml`: your legal name, d/b/a, contacts, insured amounts |
| `commonpaper/`: Standard Terms, official blank cover pages, provenance | `legal/templates/<line of business>/*.md`: your cover pages |
| `example/`: a fictional company to try it | `legal/templates/dist/`: built PDFs and `manifest.json` |
| | `legal/signed/<year>/`: executed PDFs |

Keep your templates folder next to your ledger (Favabooks reads `legal/`
beside the main ledger file). Never commit it here: it names your company,
its insurance and its negotiating positions.

## Build

Needs only [`uv`](https://docs.astral.sh/uv/); dependencies are pinned in
`build.sh`.

```bash
contracts/build.sh --root contracts/example --verify   # try the example
contracts/build.sh --root ../my-books/legal/templates --verify
contracts/build.sh --root DIR nda cloud                # matching templates only
contracts/build.sh --root DIR --docx                   # also editable .docx copies
```

`--verify` proves every attached Standard Terms page is verbatim. Builds are
byte-reproducible, so the SHA-256 of each PDF in `dist/manifest.json` names
the exact template text a signed copy came from. **Bump `version:` in a
template's front matter whenever its wording changes.**

Every template builds twice: `dist/llc/` with your legal name, and
`dist/dba/` as "<legal name> d/b/a <trade name>" (only if `parties.toml` sets
a `dba`).

## A PDF for one deal

To send a template, fill what you know and leave the rest as blanks for a
PDF editor (e.g. Stirling PDF) or the e-signature tool's text fields:

```toml
# legal/drafts/2026-11-23 acme nda.toml
template = "EX-MNDA"        # the template's id
style = "llc"               # or "dba"
output = "2026-11-23 Acme NDA - to send.pdf"   # relative to this file

[values]                    # text for each [[field]], by its bracket text
"1" = "1"
"Today's date" = "November 23, 2026"
# The other party's details table uses "Legal name of entity", "Entity type
# and state, e.g. Arizona limited liability company", "Trade name, or None"
# and "Legal name, plus d/b/a if any". A value that is itself [[...]] stays
# a blank with that new label.
```

```bash
contracts/build.sh --root DIR --fill "legal/drafts/2026-11-23 acme nda.toml" --verify
```

Fields not in `[values]` print as a small label and a writing line; the
build lists them. Keep the TOML next to the PDF as the record of what was
filled in.

## Templates folder

```text
legal/templates/
  parties.toml            [provider] legal_name, entity, dba, notice, ...
                          [insurance] limits in whole dollars (optional)
                          [build] folders = ["services", ...] (optional; order)
                          [provider.<folder>] overrides for one folder
  services/01-mutual-nda.md
  dist/                   written by the build
  build.sh                optional wrapper: exec <favabooks>/contracts/build.sh --root "$here" "$@"
```

A template is any `.md` file starting with front matter:

```markdown
---
id: EX-MNDA                 # stable id, shown and tracked in Favabooks
title: Mutual Non-Disclosure Agreement
version: 1.0
standard: Common Paper Mutual NDA 1.0
terms: Mutual-NDA/Mutual-NDA.md   # Standard Terms to attach (comma-separated)
---
```

The Markdown subset (headings, bullets, tables, `**bold**`), the
`[[placeholder]]` fields, the `{{TM}}` identity tokens and the `::parties` /
`::sign` blocks are documented at the top of `build.py`. See
`example/services/01-mutual-nda.md`.

# Where these files came from

Everything in this directory is the work of **Common Paper, Inc.**, released
under **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)**: free to
use, share and adapt, with attribution. Each standard was drafted by a
committee of 40+ attorneys (per Common Paper's READMEs). Common Paper is not a
law firm and these files are not legal advice.

Downloaded 2026-11-23.

## `standard-terms/`: the Standard Terms, as Markdown

From `github.com/CommonPaper/<repo>`, pinned to the commit below. These are the
terms each cover page **incorporates by reference**; `build.py` appends them to
every PDF for convenience.

| Standard | Version | Canonical URL | Repo @ commit |
|---|---|---|---|
| Mutual NDA | 1.0 | commonpaper.com/standards/mutual-nda/1.0 | `Mutual-NDA` @ `2a3068b6c0ab6015c440f541d5b215bc3ac2f4cb` |
| Cloud Service Agreement | 3.0 | commonpaper.com/standards/cloud-service-agreement/3.0 | `CSA` @ `3efceb01e3c8bfb7b302a5f34975aa2b084026a3` |
| Service Level Agreement | 2.0 | commonpaper.com/standards/service-level-agreement/2.0 | `SLA` @ `5b0e6336f058a66c4976d70ecabf1f5fb9ef3af4` |
| Professional Services Agreement | 1.1 | commonpaper.com/standards/professional-services-agreement/1.1 | `PSA` @ `3fb650a72d229f6d6e6d64abebae5e83c6699535` |
| Data Processing Agreement | 1.1 | commonpaper.com/standards/data-processing-agreement/1.1 | `DPA` @ `9f1c40d3fb0bb900397a919d058a9c0870f6b0f0` |
| Business Associate Agreement | 1.0 | commonpaper.com/standards/business-associate-agreement/1.0 | `BAA` @ `5f1fd992df1d0c78bf69997e1881e4107fa75695` |
| AI Addendum | 1.0 | commonpaper.com/standards/ai-addendum/1.0 | `AI-Addendum` @ `6d9b044df73a2477c177e5989fca7f8d27df9387` |

**Verified against the published versions.** Each file was compared word by
word with the page at its canonical URL on 2026-11-23. All matched except one
phrase:

- **Mutual NDA §2(b)**: GitHub reads "no less protective *of the Disclosing
  Party* than"; the published page and Common Paper's own downloadable DOCX
  read "no less protective than". The cover page incorporates the terms "identical to
  those posted at" the URL, so the published text governs. **Our copy was
  edited to match it.** This is the only edit made to any file here.

The DPA differed only in list numbering (roman numerals), and the AI Addendum
and NDA only in footer/attribution lines.

## `official/`: Common Paper's own cover pages

Downloaded unchanged from the "download" links on each standard's page, e.g.
`commonpaper.com/standards/cloud-service-agreement/3.0/cover-page-docx`. These
are the blank originals. Our filled versions (`../coverpages/`) follow their
rows and wording; anything we added is listed in each cover page's "Other
Changes" row, which is where Common Paper says modifications belong.

## Re-checking for a new version

Common Paper never changes a published version; it publishes a new one. To
adopt a new version, download it next to the old one, update the cover page's
version and URL, and re-run the word-level comparison.
